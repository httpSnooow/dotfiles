using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

namespace GlazeInactiveDim
{
    public interface IAcrylicBackdropBackend
    {
        bool IsWindow(IntPtr hwnd);
        bool IsWindowVisible(IntPtr hwnd);
        bool IsWindowCloaked(IntPtr hwnd);
        string GetClassName(IntPtr hwnd);
        bool TryGetSystemBackdropType(IntPtr hwnd, out int backdropType);
        bool SetSystemBackdropType(IntPtr hwnd, int backdropType);
        bool IsForegroundWindow(IntPtr hwnd);
        void SendNcActivate(IntPtr hwnd, bool active);
    }

    public sealed class Win32AcrylicBackdropBackend : IAcrylicBackdropBackend
    {
        private const int DWMWA_CLOAKED = 14;
        private const int DWMWA_SYSTEMBACKDROP_TYPE = 38;
        private const uint WM_NCACTIVATE = 0x0086;
        private const uint SMTO_ABORTIFHUNG = 0x0002;
        private const uint NcActivateTimeoutMs = 50;

        private delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

        [DllImport("user32.dll", EntryPoint = "IsWindow")]
        private static extern bool Win32IsWindow(IntPtr hWnd);

        [DllImport("user32.dll", EntryPoint = "IsWindowVisible")]
        private static extern bool Win32IsWindowVisible(IntPtr hWnd);

        [DllImport("user32.dll")]
        private static extern IntPtr GetForegroundWindow();

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetClassNameW(IntPtr hWnd, StringBuilder lpClassName, int nMaxCount);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern IntPtr SendMessageTimeoutW(
            IntPtr hWnd,
            uint msg,
            IntPtr wParam,
            IntPtr lParam,
            uint fuFlags,
            uint uTimeout,
            out IntPtr lpdwResult);

        [DllImport("user32.dll")]
        private static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);

        [DllImport("dwmapi.dll")]
        private static extern int DwmGetWindowAttribute(IntPtr hwnd, int dwAttribute, out int pvAttribute, int cbAttribute);

        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int dwAttribute, ref int pvAttribute, int cbAttribute);

        public bool IsWindow(IntPtr hwnd)
        {
            return hwnd != IntPtr.Zero && Win32IsWindow(hwnd);
        }

        public bool IsWindowVisible(IntPtr hwnd)
        {
            return hwnd != IntPtr.Zero && Win32IsWindowVisible(hwnd);
        }

        public bool IsWindowCloaked(IntPtr hwnd)
        {
            if (hwnd == IntPtr.Zero)
                return false;

            int cloaked = 0;
            int hr = DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, out cloaked, sizeof(int));
            return hr == 0 && cloaked != 0;
        }

        public string GetClassName(IntPtr hwnd)
        {
            if (hwnd == IntPtr.Zero)
                return string.Empty;

            StringBuilder sb = new StringBuilder(128);
            int len = GetClassNameW(hwnd, sb, sb.Capacity);
            return len > 0 ? sb.ToString() : string.Empty;
        }

        public bool TryGetSystemBackdropType(IntPtr hwnd, out int backdropType)
        {
            backdropType = 0;
            if (hwnd == IntPtr.Zero)
                return false;

            int val = 0;
            int hr = DwmGetWindowAttribute(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, out val, sizeof(int));
            if (hr != 0)
                return false;

            backdropType = val;
            return true;
        }

        public bool SetSystemBackdropType(IntPtr hwnd, int backdropType)
        {
            if (hwnd == IntPtr.Zero)
                return false;

            int val = backdropType;
            return DwmSetWindowAttribute(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, ref val, sizeof(int)) == 0;
        }

        public bool IsForegroundWindow(IntPtr hwnd)
        {
            return hwnd != IntPtr.Zero && GetForegroundWindow() == hwnd;
        }

        public void SendNcActivate(IntPtr hwnd, bool active)
        {
            if (hwnd == IntPtr.Zero)
                return;

            IntPtr result;
            SendMessageTimeoutW(
                hwnd,
                WM_NCACTIVATE,
                active ? new IntPtr(1) : IntPtr.Zero,
                IntPtr.Zero,
                SMTO_ABORTIFHUNG,
                NcActivateTimeoutMs,
                out result);
        }

        public static List<IntPtr> EnumVisibleWindows()
        {
            List<IntPtr> handles = new List<IntPtr>();
            EnumWindows(delegate(IntPtr hWnd, IntPtr lParam)
            {
                if (Win32IsWindowVisible(hWnd))
                    handles.Add(hWnd);
                return true;
            }, IntPtr.Zero);
            return handles;
        }
    }

    public sealed class AcrylicBackdropRestorer
    {
        public const int BackdropNone = 1;
        public const int BackdropAcrylic = 3;
        public const string WezTermClassName = "org.wezfurlong.wezterm";

        private readonly IAcrylicBackdropBackend _backend;

        public AcrylicBackdropRestorer(IAcrylicBackdropBackend backend)
        {
            _backend = backend ?? new Win32AcrylicBackdropBackend();
        }

        public bool TryRestore(IntPtr hwnd)
        {
            if (hwnd == IntPtr.Zero || !_backend.IsWindow(hwnd))
                return false;

            if (!_backend.IsWindowVisible(hwnd) || _backend.IsWindowCloaked(hwnd))
                return false;

            string className = _backend.GetClassName(hwnd);
            if (!string.Equals(className, WezTermClassName, StringComparison.OrdinalIgnoreCase))
                return false;

            int backdropType;
            if (!_backend.TryGetSystemBackdropType(hwnd, out backdropType) || backdropType != BackdropAcrylic)
                return false;

            bool isForeground = _backend.IsForegroundWindow(hwnd);
            if (!isForeground)
                _backend.SendNcActivate(hwnd, true);

            if (!_backend.SetSystemBackdropType(hwnd, BackdropNone))
            {
                if (!isForeground)
                    _backend.SendNcActivate(hwnd, false);
                return false;
            }

            bool restored = _backend.SetSystemBackdropType(hwnd, BackdropAcrylic);
            if (!isForeground)
                _backend.SendNcActivate(hwnd, false);

            return restored;
        }

        public int RestoreAll(IEnumerable<IntPtr> handles)
        {
            if (handles == null)
                return 0;

            int restored = 0;
            foreach (IntPtr hwnd in handles)
            {
                if (TryRestore(hwnd))
                    restored++;
            }
            return restored;
        }
    }

    public sealed class AcrylicThemeRefreshPolicy
    {
        public const uint WM_SYSCOLORCHANGE = 0x0015;
        public const uint WM_SETTINGCHANGE = 0x001A;
        public const uint WM_THEMECHANGED = 0x031A;
        public const uint WM_DWMCOMPOSITIONCHANGED = 0x031E;
        public const uint WM_DWMCOLORIZATIONCOLORCHANGED = 0x0320;
        public const int DefaultDebounceMs = 180;

        private readonly int _debounceMs;
        private bool _pending;
        private long _dueAtMs;

        public AcrylicThemeRefreshPolicy(int debounceMs = DefaultDebounceMs)
        {
            _debounceMs = Math.Max(16, debounceMs);
        }

        public bool IsPending
        {
            get { return _pending; }
        }

        public static bool IsRelevantBroadcast(uint msg)
        {
            return msg == WM_SYSCOLORCHANGE ||
                   msg == WM_THEMECHANGED ||
                   msg == WM_SETTINGCHANGE ||
                   msg == WM_DWMCOMPOSITIONCHANGED ||
                   msg == WM_DWMCOLORIZATIONCOLORCHANGED;
        }

        public bool OnBroadcast(uint msg, long nowMs)
        {
            if (!IsRelevantBroadcast(msg))
                return false;

            _pending = true;
            _dueAtMs = nowMs + _debounceMs;
            return true;
        }

        public bool ShouldFlush(long nowMs)
        {
            if (!_pending || nowMs < _dueAtMs)
                return false;

            _pending = false;
            return true;
        }
    }

    internal sealed class AcrylicUncloakWatcher : IDisposable
    {
        private const uint EVENT_OBJECT_CREATE = 0x8000;
        private const uint EVENT_OBJECT_DESTROY = 0x8001;
        private const uint EVENT_OBJECT_SHOW = 0x8002;
        private const uint EVENT_OBJECT_UNCLOAKED = 0x8018;
        private const uint WINEVENT_OUTOFCONTEXT = 0x0000;
        private const uint WINEVENT_SKIPOWNPROCESS = 0x0002;
        private const int OBJID_WINDOW = 0;
        private const int CHILDID_SELF = 0;
        private const uint WM_QUIT = 0x0012;
        private const uint WM_TIMER = 0x0113;
        private const uint ShieldTickIntervalMs = 16;
        private const uint WS_POPUP = 0x80000000u;
        private const uint WS_EX_TOOLWINDOW = 0x00000080u;
        private const uint WS_EX_NOACTIVATE = 0x08000000u;

        [StructLayout(LayoutKind.Sequential)]
        private struct MSG
        {
            public IntPtr hwnd;
            public uint message;
            public IntPtr wParam;
            public IntPtr lParam;
            public uint time;
            public int ptX;
            public int ptY;
        }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        private struct WNDCLASSEX
        {
            public uint cbSize;
            public uint style;
            public WndProcDelegate lpfnWndProc;
            public int cbClsExtra;
            public int cbWndExtra;
            public IntPtr hInstance;
            public IntPtr hIcon;
            public IntPtr hCursor;
            public IntPtr hbrBackground;
            public string lpszMenuName;
            public string lpszClassName;
            public IntPtr hIconSm;
        }

        private delegate IntPtr WndProcDelegate(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);

        private delegate void WinEventDelegate(
            IntPtr hWinEventHook,
            uint eventType,
            IntPtr hwnd,
            int idObject,
            int idChild,
            uint dwEventThread,
            uint dwmsEventTime);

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
        private static extern bool PeekMessageW(out MSG lpMsg, IntPtr hWnd, uint wMsgFilterMin, uint wMsgFilterMax, uint wRemoveMsg);

        [DllImport("user32.dll")]
        private static extern int GetMessageW(out MSG lpMsg, IntPtr hWnd, uint wMsgFilterMin, uint wMsgFilterMax);

        [DllImport("user32.dll")]
        private static extern bool TranslateMessage(ref MSG lpMsg);

        [DllImport("user32.dll")]
        private static extern IntPtr DispatchMessageW(ref MSG lpMsg);

        [DllImport("user32.dll")]
        private static extern bool PostThreadMessageW(uint idThread, uint msg, IntPtr wParam, IntPtr lParam);

        [DllImport("user32.dll")]
        private static extern UIntPtr SetTimer(IntPtr hWnd, UIntPtr nIDEvent, uint uElapse, IntPtr lpTimerFunc);

        [DllImport("user32.dll")]
        private static extern bool KillTimer(IntPtr hWnd, UIntPtr uIDEvent);

        [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern ushort RegisterClassExW(ref WNDCLASSEX lpwcx);

        [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool UnregisterClassW(string lpClassName, IntPtr hInstance);

        [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr CreateWindowExW(
            uint dwExStyle,
            string lpClassName,
            string lpWindowName,
            uint dwStyle,
            int x,
            int y,
            int nWidth,
            int nHeight,
            IntPtr hWndParent,
            IntPtr hMenu,
            IntPtr hInstance,
            IntPtr lpParam);

        [DllImport("user32.dll")]
        private static extern bool DestroyWindow(IntPtr hWnd);

        [DllImport("user32.dll")]
        private static extern IntPtr DefWindowProcW(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);

        [DllImport("kernel32.dll")]
        private static extern uint GetCurrentThreadId();

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
        private static extern IntPtr GetModuleHandleW(string lpModuleName);

        private readonly AcrylicBackdropRestorer _restorer;
        private readonly WezTermStartupShield _startupShield;
        private readonly AcrylicThemeRefreshPolicy _themeRefresh = new AcrylicThemeRefreshPolicy();
        private readonly Stopwatch _clock = Stopwatch.StartNew();
        private readonly WinEventDelegate _winEventProc;
        private readonly WndProcDelegate _wndProc;
        private readonly CancellationTokenRegistration _cancelReg;
        private readonly Thread _thread;
        private readonly object _stateLock = new object();
        private uint _threadId;
        private UIntPtr _tickTimerId;
        private bool _stopping;
        private bool _disposed;

        private AcrylicUncloakWatcher(CancellationToken stopToken)
        {
            _restorer = new AcrylicBackdropRestorer(new Win32AcrylicBackdropBackend());
            _startupShield = new WezTermStartupShield(new Win32StartupShieldBackend());
            _winEventProc = OnWinEvent;
            _wndProc = OnBroadcastWndProc;
            _cancelReg = stopToken.Register(SignalStop);
            _thread = new Thread(Run)
            {
                IsBackground = true,
                Name = "WezTerm Acrylic Uncloak"
            };
            _thread.SetApartmentState(ApartmentState.STA);
            _thread.Start();
        }

        public static IDisposable Start(CancellationToken stopToken)
        {
            return new AcrylicUncloakWatcher(stopToken);
        }

        private void SignalStop()
        {
            uint tid;
            lock (_stateLock)
            {
                _stopping = true;
                tid = _threadId;
            }
            if (tid != 0)
            {
                try { PostThreadMessageW(tid, WM_QUIT, IntPtr.Zero, IntPtr.Zero); } catch { }
            }
        }

        private void EnsureTickTimer()
        {
            bool needTimer = _startupShield.ActiveCount > 0 || _themeRefresh.IsPending;
            if (needTimer)
            {
                if (_tickTimerId == UIntPtr.Zero)
                    _tickTimerId = SetTimer(IntPtr.Zero, UIntPtr.Zero, ShieldTickIntervalMs, IntPtr.Zero);
            }
            else if (_tickTimerId != UIntPtr.Zero)
            {
                KillTimer(IntPtr.Zero, _tickTimerId);
                _tickTimerId = UIntPtr.Zero;
            }
        }

        private IntPtr OnBroadcastWndProc(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam)
        {
            if (_themeRefresh.OnBroadcast(msg, _clock.ElapsedMilliseconds))
                EnsureTickTimer();

            return DefWindowProcW(hWnd, msg, wParam, lParam);
        }

        private void Run()
        {
            // Force Win32 message queue creation before publishing _threadId so PostThreadMessage(WM_QUIT) cannot race.
            MSG initMsg;
            PeekMessageW(out initMsg, IntPtr.Zero, 0, 0, 0);

            uint tid = GetCurrentThreadId();
            lock (_stateLock)
            {
                _threadId = tid;
                if (_stopping)
                    return;
            }

            IntPtr uncloakHook = IntPtr.Zero;
            IntPtr lifecycleHook = IntPtr.Zero;
            IntPtr hInstance = GetModuleHandleW(null);
            string listenerClass = "GlazeWezTermAcrylicListener_" + tid;
            IntPtr listenerHwnd = IntPtr.Zero;
            bool registeredClass = false;
            try
            {
                // Hidden unowned top-level window (never shown) receives HWND_BROADCAST theme/DWM messages
                // (WM_THEMECHANGED from SetSystemVisualStyle, WM_SETTINGCHANGE, WM_DWMCOLORIZATIONCOLORCHANGED).
                WNDCLASSEX wc = new WNDCLASSEX
                {
                    cbSize = (uint)Marshal.SizeOf(typeof(WNDCLASSEX)),
                    lpfnWndProc = _wndProc,
                    hInstance = hInstance,
                    lpszClassName = listenerClass
                };
                if (RegisterClassExW(ref wc) != 0)
                {
                    registeredClass = true;
                    listenerHwnd = CreateWindowExW(
                        WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
                        listenerClass,
                        string.Empty,
                        WS_POPUP,
                        0, 0, 0, 0,
                        IntPtr.Zero,
                        IntPtr.Zero,
                        hInstance,
                        IntPtr.Zero);
                }

                uncloakHook = SetWinEventHook(
                    EVENT_OBJECT_UNCLOAKED,
                    EVENT_OBJECT_UNCLOAKED,
                    IntPtr.Zero,
                    _winEventProc,
                    0,
                    0,
                    WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS);

                lifecycleHook = SetWinEventHook(
                    EVENT_OBJECT_CREATE,
                    EVENT_OBJECT_SHOW,
                    IntPtr.Zero,
                    _winEventProc,
                    0,
                    0,
                    WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS);

                // Heal any WezTerm window that was uncloaked before this watcher started (e.g. daemon restart).
                try
                {
                    _restorer.RestoreAll(Win32AcrylicBackdropBackend.EnumVisibleWindows());
                }
                catch
                {
                }

                MSG msg;
                while (GetMessageW(out msg, IntPtr.Zero, 0, 0) > 0)
                {
                    if (msg.message == WM_TIMER && _tickTimerId != UIntPtr.Zero && msg.wParam == (IntPtr)(long)_tickTimerId.ToUInt64())
                    {
                        try
                        {
                            long nowMs = _clock.ElapsedMilliseconds;
                            _startupShield.Tick(nowMs);
                            if (_themeRefresh.ShouldFlush(nowMs))
                                _restorer.RestoreAll(Win32AcrylicBackdropBackend.EnumVisibleWindows());
                            EnsureTickTimer();
                        }
                        catch
                        {
                        }
                        continue;
                    }
                    TranslateMessage(ref msg);
                    DispatchMessageW(ref msg);
                }
            }
            finally
            {
                if (_tickTimerId != UIntPtr.Zero)
                {
                    try { KillTimer(IntPtr.Zero, _tickTimerId); } catch { }
                    _tickTimerId = UIntPtr.Zero;
                }
                if (lifecycleHook != IntPtr.Zero)
                {
                    try { UnhookWinEvent(lifecycleHook); } catch { }
                }
                if (uncloakHook != IntPtr.Zero)
                {
                    try { UnhookWinEvent(uncloakHook); } catch { }
                }
                if (listenerHwnd != IntPtr.Zero)
                {
                    try { DestroyWindow(listenerHwnd); } catch { }
                }
                if (registeredClass)
                {
                    try { UnregisterClassW(listenerClass, hInstance); } catch { }
                }
                try { _startupShield.Dispose(); } catch { }
            }
        }

        private void OnWinEvent(
            IntPtr hWinEventHook,
            uint eventType,
            IntPtr hwnd,
            int idObject,
            int idChild,
            uint dwEventThread,
            uint dwmsEventTime)
        {
            if (idObject != OBJID_WINDOW || idChild != CHILDID_SELF || hwnd == IntPtr.Zero)
                return;

            try
            {
                if (eventType == EVENT_OBJECT_UNCLOAKED)
                {
                    _restorer.TryRestore(hwnd);
                }
                else if (eventType == EVENT_OBJECT_CREATE)
                {
                    if (_startupShield.OnWindowCreated(hwnd, _clock.ElapsedMilliseconds))
                        EnsureTickTimer();
                }
                else if (eventType == EVENT_OBJECT_SHOW)
                {
                    _startupShield.OnWindowShown(hwnd, _clock.ElapsedMilliseconds);
                    EnsureTickTimer();
                }
                else if (eventType == EVENT_OBJECT_DESTROY)
                {
                    _startupShield.OnWindowDestroyed(hwnd);
                    EnsureTickTimer();
                }
            }
            catch
            {
            }
        }

        public void Dispose()
        {
            if (_disposed)
                return;
            _disposed = true;
            try { _cancelReg.Dispose(); } catch { }
            SignalStop();
            try { _thread.Join(1200); } catch { }
        }
    }
}
