using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

namespace GlazeInactiveDim
{
    public struct WindowRect
    {
        public int Left;
        public int Top;
        public int Right;
        public int Bottom;

        public int Width { get { return Right - Left; } }
        public int Height { get { return Bottom - Top; } }

        public bool IsOnScreen
        {
            get { return Left > -10000 && Top > -10000 && Width >= 100 && Height >= 100; }
        }
    }

    public interface IStartupShieldBackend
    {
        bool IsWindow(IntPtr hwnd);
        bool IsWindowVisible(IntPtr hwnd);
        string GetClassName(IntPtr hwnd);
        bool TryGetWindowRect(IntPtr hwnd, out WindowRect rect);
        long GetExStyle(IntPtr hwnd);
        bool SetExStyle(IntPtr hwnd, long exStyle);
        bool TrySetLayeredAlpha(IntPtr hwnd, byte alpha);
    }

    public sealed class Win32StartupShieldBackend : IStartupShieldBackend
    {
        private const int GWL_EXSTYLE = -20;
        private const uint LWA_ALPHA = 0x00000002;

        [StructLayout(LayoutKind.Sequential)]
        private struct RECT
        {
            public int Left;
            public int Top;
            public int Right;
            public int Bottom;
        }

        [DllImport("kernel32.dll")]
        private static extern void SetLastError(uint dwErrCode);

        [DllImport("user32.dll", EntryPoint = "IsWindow")]
        private static extern bool Win32IsWindow(IntPtr hWnd);

        [DllImport("user32.dll", EntryPoint = "IsWindowVisible")]
        private static extern bool Win32IsWindowVisible(IntPtr hWnd);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetClassNameW(IntPtr hWnd, StringBuilder lpClassName, int nMaxCount);

        [DllImport("user32.dll")]
        private static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);

        [DllImport("user32.dll", EntryPoint = "GetWindowLongPtrW", SetLastError = true)]
        private static extern IntPtr GetWindowLongPtr64(IntPtr hWnd, int nIndex);

        [DllImport("user32.dll", EntryPoint = "GetWindowLongW", SetLastError = true)]
        private static extern int GetWindowLong32(IntPtr hWnd, int nIndex);

        [DllImport("user32.dll", EntryPoint = "SetWindowLongPtrW", SetLastError = true)]
        private static extern IntPtr SetWindowLongPtr64(IntPtr hWnd, int nIndex, IntPtr dwNewLong);

        [DllImport("user32.dll", EntryPoint = "SetWindowLongW", SetLastError = true)]
        private static extern int SetWindowLong32(IntPtr hWnd, int nIndex, int dwNewLong);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool SetLayeredWindowAttributes(IntPtr hwnd, uint crKey, byte bAlpha, uint dwFlags);

        public bool IsWindow(IntPtr hwnd)
        {
            return hwnd != IntPtr.Zero && Win32IsWindow(hwnd);
        }

        public bool IsWindowVisible(IntPtr hwnd)
        {
            return hwnd != IntPtr.Zero && Win32IsWindowVisible(hwnd);
        }

        public string GetClassName(IntPtr hwnd)
        {
            if (hwnd == IntPtr.Zero)
                return string.Empty;

            StringBuilder sb = new StringBuilder(128);
            int len = GetClassNameW(hwnd, sb, sb.Capacity);
            return len > 0 ? sb.ToString() : string.Empty;
        }

        public bool TryGetWindowRect(IntPtr hwnd, out WindowRect rect)
        {
            rect = new WindowRect();
            if (hwnd == IntPtr.Zero)
                return false;

            RECT r;
            if (!GetWindowRect(hwnd, out r))
                return false;

            rect.Left = r.Left;
            rect.Top = r.Top;
            rect.Right = r.Right;
            rect.Bottom = r.Bottom;
            return true;
        }

        public long GetExStyle(IntPtr hwnd)
        {
            if (IntPtr.Size == 8)
                return GetWindowLongPtr64(hwnd, GWL_EXSTYLE).ToInt64();
            return GetWindowLong32(hwnd, GWL_EXSTYLE);
        }

        public bool SetExStyle(IntPtr hwnd, long exStyle)
        {
            SetLastError(0);
            if (IntPtr.Size == 8)
            {
                IntPtr prev = SetWindowLongPtr64(hwnd, GWL_EXSTYLE, new IntPtr(exStyle));
                return prev != IntPtr.Zero || Marshal.GetLastWin32Error() == 0;
            }
            int prev32 = SetWindowLong32(hwnd, GWL_EXSTYLE, (int)exStyle);
            return prev32 != 0 || Marshal.GetLastWin32Error() == 0;
        }

        public bool TrySetLayeredAlpha(IntPtr hwnd, byte alpha)
        {
            return SetLayeredWindowAttributes(hwnd, 0, alpha, LWA_ALPHA);
        }
    }

    // Hides a newly created WezTerm window at alpha=0 until GlazeWM places it on-screen
    // and ANGLE/EGL finishes painting its first dark Acrylic frame, preventing the ~80ms
    // bare-Acrylic gray rectangle flash on startup.
    public sealed class WezTermStartupShield : IDisposable
    {
        public const long WS_EX_LAYERED = 0x00080000L;
        public const int DefaultOnScreenSettleMs = 110;
        public const int DefaultMaxShieldMs = 650;

        private sealed class ShieldEntry
        {
            public IntPtr Handle;
            public bool HadLayeredStyle;
            public long OriginalExStyle;
            public long CreatedAtMs;
            public long HardDeadlineMs;
            public long RevealAtMs;
            public bool SeenOnScreen;
            public int LastWidth;
            public int LastHeight;
        }

        private readonly IStartupShieldBackend _backend;
        private readonly int _onScreenSettleMs;
        private readonly int _maxShieldMs;
        private readonly HashSet<IntPtr> _pendingCreate = new HashSet<IntPtr>();
        private readonly Dictionary<IntPtr, ShieldEntry> _entries = new Dictionary<IntPtr, ShieldEntry>();
        private bool _disposed;

        public WezTermStartupShield(
            IStartupShieldBackend backend,
            int onScreenSettleMs = DefaultOnScreenSettleMs,
            int maxShieldMs = DefaultMaxShieldMs)
        {
            _backend = backend ?? new Win32StartupShieldBackend();
            _onScreenSettleMs = Math.Max(16, onScreenSettleMs);
            _maxShieldMs = Math.Max(_onScreenSettleMs, maxShieldMs);
        }

        public int ActiveCount
        {
            get { return _entries.Count; }
        }

        public bool OnWindowCreated(IntPtr hwnd, long nowMs)
        {
            if (_disposed || hwnd == IntPtr.Zero || _entries.ContainsKey(hwnd))
                return false;

            if (!_backend.IsWindow(hwnd))
                return false;

            string className = _backend.GetClassName(hwnd);
            if (!string.Equals(className, AcrylicBackdropRestorer.WezTermClassName, StringComparison.OrdinalIgnoreCase))
                return false;

            // Defer WS_EX_LAYERED mutation until EVENT_OBJECT_SHOW so WezTerm finishes
            // post-CreateWindowEx initialization (e.g. DragAcceptFiles -> WS_EX_ACCEPTFILES).
            if (_backend.IsWindowVisible(hwnd))
                return ArmShield(hwnd, nowMs);

            _pendingCreate.Add(hwnd);
            return false;
        }

        public bool OnWindowShown(IntPtr hwnd, long nowMs)
        {
            if (_disposed || hwnd == IntPtr.Zero)
                return false;

            ShieldEntry entry;
            if (_entries.TryGetValue(hwnd, out entry))
            {
                entry.HardDeadlineMs = Math.Max(entry.HardDeadlineMs, nowMs + _maxShieldMs);
                UpdateEntryRect(entry, nowMs);
                return false;
            }

            if (!_pendingCreate.Remove(hwnd))
                return false;

            return ArmShield(hwnd, nowMs);
        }

        private bool ArmShield(IntPtr hwnd, long nowMs)
        {
            if (!_backend.IsWindow(hwnd))
                return false;

            long origEx = _backend.GetExStyle(hwnd);
            bool hadLayered = (origEx & WS_EX_LAYERED) != 0;
            if (hadLayered)
                return false;

            if (!_backend.SetExStyle(hwnd, origEx | WS_EX_LAYERED))
                return false;

            if (!_backend.TrySetLayeredAlpha(hwnd, 0))
            {
                _backend.SetExStyle(hwnd, origEx);
                return false;
            }

            ShieldEntry entry = new ShieldEntry
            {
                Handle = hwnd,
                HadLayeredStyle = false,
                OriginalExStyle = origEx,
                CreatedAtMs = nowMs,
                HardDeadlineMs = nowMs + _maxShieldMs,
                RevealAtMs = nowMs + _maxShieldMs,
                SeenOnScreen = false,
            };

            WindowRect rect;
            if (_backend.IsWindowVisible(hwnd) && _backend.TryGetWindowRect(hwnd, out rect) && rect.IsOnScreen)
            {
                entry.SeenOnScreen = true;
                entry.LastWidth = rect.Width;
                entry.LastHeight = rect.Height;
                entry.RevealAtMs = Math.Min(entry.HardDeadlineMs, nowMs + _onScreenSettleMs);
            }

            _entries[hwnd] = entry;
            return true;
        }

        public void OnWindowDestroyed(IntPtr hwnd)
        {
            if (hwnd == IntPtr.Zero)
                return;
            _pendingCreate.Remove(hwnd);
            _entries.Remove(hwnd);
        }

        public int Tick(long nowMs)
        {
            if (_disposed || _entries.Count == 0)
                return 0;

            List<IntPtr> toReveal = null;
            List<IntPtr> dead = null;

            foreach (KeyValuePair<IntPtr, ShieldEntry> kv in _entries)
            {
                IntPtr hwnd = kv.Key;
                ShieldEntry entry = kv.Value;

                if (!_backend.IsWindow(hwnd))
                {
                    if (dead == null) dead = new List<IntPtr>();
                    dead.Add(hwnd);
                    continue;
                }

                UpdateEntryRect(entry, nowMs);

                if (nowMs >= entry.RevealAtMs || nowMs >= entry.HardDeadlineMs)
                {
                    if (toReveal == null) toReveal = new List<IntPtr>();
                    toReveal.Add(hwnd);
                }
            }

            if (dead != null)
            {
                for (int i = 0; i < dead.Count; i++)
                    _entries.Remove(dead[i]);
            }

            int revealed = 0;
            if (toReveal != null)
            {
                for (int i = 0; i < toReveal.Count; i++)
                {
                    ShieldEntry entry;
                    if (_entries.TryGetValue(toReveal[i], out entry))
                    {
                        _entries.Remove(toReveal[i]);
                        RevealEntry(entry);
                        revealed++;
                    }
                }
            }

            return revealed;
        }

        public void RevealAll()
        {
            if (_entries.Count == 0)
                return;

            List<ShieldEntry> list = new List<ShieldEntry>(_entries.Values);
            _entries.Clear();
            for (int i = 0; i < list.Count; i++)
                RevealEntry(list[i]);
        }

        private void UpdateEntryRect(ShieldEntry entry, long nowMs)
        {
            if (!_backend.IsWindowVisible(entry.Handle))
                return;

            WindowRect rect;
            if (!_backend.TryGetWindowRect(entry.Handle, out rect) || !rect.IsOnScreen)
                return;

            if (!entry.SeenOnScreen)
            {
                entry.SeenOnScreen = true;
                entry.LastWidth = rect.Width;
                entry.LastHeight = rect.Height;
                entry.RevealAtMs = Math.Min(entry.HardDeadlineMs, nowMs + _onScreenSettleMs);
            }
            else if (Math.Abs(rect.Width - entry.LastWidth) > 20 || Math.Abs(rect.Height - entry.LastHeight) > 20)
            {
                // Window was resized into its tile after appearing on-screen; give ANGLE a fresh settle window.
                entry.LastWidth = rect.Width;
                entry.LastHeight = rect.Height;
                entry.RevealAtMs = Math.Min(entry.HardDeadlineMs, nowMs + _onScreenSettleMs);
            }
        }

        private void RevealEntry(ShieldEntry entry)
        {
            if (entry == null || !_backend.IsWindow(entry.Handle))
                return;

            try
            {
                _backend.TrySetLayeredAlpha(entry.Handle, 255);
                if (!entry.HadLayeredStyle)
                {
                    long curEx = _backend.GetExStyle(entry.Handle);
                    _backend.SetExStyle(entry.Handle, curEx & ~WS_EX_LAYERED);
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
            RevealAll();
        }
    }
}
