using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace GlazeInactiveDim
{
    public interface IWindowOpacityBackend
    {
        bool IsWindow(IntPtr hwnd);
        long GetExStyle(IntPtr hwnd);
        bool SetExStyle(IntPtr hwnd, long exStyle);
        bool TryGetLayeredAttributes(IntPtr hwnd, out uint colorKey, out byte alpha, out uint flags);
        bool TrySetLayeredAttributes(IntPtr hwnd, uint colorKey, byte alpha, uint flags);
    }

    public sealed class Win32WindowOpacityBackend : IWindowOpacityBackend
    {
        private const int GWL_EXSTYLE = -20;

        [DllImport("user32.dll")]
        private static extern bool IsWindow(IntPtr hWnd);

        [DllImport("user32.dll", EntryPoint = "GetWindowLongPtrW", SetLastError = true)]
        private static extern IntPtr GetWindowLongPtr64(IntPtr hWnd, int nIndex);

        [DllImport("user32.dll", EntryPoint = "SetWindowLongPtrW", SetLastError = true)]
        private static extern IntPtr SetWindowLongPtr64(IntPtr hWnd, int nIndex, IntPtr dwNewLong);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool GetLayeredWindowAttributes(IntPtr hwnd, out uint pcrKey, out byte pbAlpha, out uint pdwFlags);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool SetLayeredWindowAttributes(IntPtr hwnd, uint crKey, byte bAlpha, uint dwFlags);

        bool IWindowOpacityBackend.IsWindow(IntPtr hwnd) { return IsWindow(hwnd); }

        public long GetExStyle(IntPtr hwnd)
        {
            return GetWindowLongPtr64(hwnd, GWL_EXSTYLE).ToInt64();
        }

        public bool SetExStyle(IntPtr hwnd, long exStyle)
        {
            SetWindowLongPtr64(hwnd, GWL_EXSTYLE, new IntPtr(exStyle));
            return (GetExStyle(hwnd) & 0x00080000L) == (exStyle & 0x00080000L);
        }

        public bool TryGetLayeredAttributes(IntPtr hwnd, out uint colorKey, out byte alpha, out uint flags)
        {
            return GetLayeredWindowAttributes(hwnd, out colorKey, out alpha, out flags);
        }

        public bool TrySetLayeredAttributes(IntPtr hwnd, uint colorKey, byte alpha, uint flags)
        {
            return SetLayeredWindowAttributes(hwnd, colorKey, alpha, flags);
        }
    }

    public sealed class WindowDimmer : IDisposable
    {
        private const long WS_EX_LAYERED = 0x00080000L;
        private const uint LWA_ALPHA = 0x00000002u;

        private sealed class DimRecord
        {
            public bool AddedLayeredStyle;
            public uint OrigColorKey;
            public byte OrigAlpha;
            public uint OrigFlags;
            public byte AppliedAlpha;
        }

        private readonly IWindowOpacityBackend _backend;
        private readonly Dictionary<IntPtr, DimRecord> _dimmed = new Dictionary<IntPtr, DimRecord>();
        private readonly object _lock = new object();
        private bool _disposed;

        public WindowDimmer(IWindowOpacityBackend backend)
        {
            _backend = backend ?? new Win32WindowOpacityBackend();
        }

        public int DimmedCount
        {
            get { lock (_lock) { return _dimmed.Count; } }
        }

        public void Reconcile(List<DimWindowNode> visibleWindows, InactiveDimConfig config)
        {
            lock (_lock)
            {
                if (_disposed)
                    return;

                if (config == null || !config.Enabled || visibleWindows == null)
                {
                    RestoreAllUnlocked();
                    return;
                }

                byte targetAlpha = config.TargetAlphaByte;
                HashSet<IntPtr> shouldStayDimmed = new HashSet<IntPtr>();

                for (int i = 0; i < visibleWindows.Count; i++)
                {
                    DimWindowNode w = visibleWindows[i];
                    if (DimPolicy.ShouldDim(w, config))
                    {
                        shouldStayDimmed.Add(w.Handle);
                        TryApplyDimUnlocked(w.Handle, targetAlpha);
                    }
                    else if (w.Handle != IntPtr.Zero && _dimmed.ContainsKey(w.Handle))
                    {
                        RestoreUnlocked(w.Handle);
                    }
                }

                // Restore any previously dimmed handle no longer in the dimmed set
                List<IntPtr> toRestore = new List<IntPtr>();
                foreach (IntPtr h in _dimmed.Keys)
                {
                    if (!shouldStayDimmed.Contains(h))
                        toRestore.Add(h);
                }
                for (int i = 0; i < toRestore.Count; i++)
                {
                    RestoreUnlocked(toRestore[i]);
                }
            }
        }

        public void RestoreAll()
        {
            lock (_lock)
            {
                RestoreAllUnlocked();
            }
        }

        private void TryApplyDimUnlocked(IntPtr hwnd, byte targetAlpha)
        {
            if (hwnd == IntPtr.Zero || !_backend.IsWindow(hwnd))
                return;

            DimRecord existing;
            if (_dimmed.TryGetValue(hwnd, out existing))
            {
                // Coordinate with WindowHider: if currently hidden at alpha==0 during animation, do not touch!
                uint curCk, curFl;
                byte curA;
                if (_backend.TryGetLayeredAttributes(hwnd, out curCk, out curA, out curFl) && curA == 0)
                    return;

                if (existing.AppliedAlpha != targetAlpha)
                {
                    if (_backend.TrySetLayeredAttributes(hwnd, existing.OrigColorKey, targetAlpha, LWA_ALPHA))
                        existing.AppliedAlpha = targetAlpha;
                }
                return;
            }

            long exStyle = _backend.GetExStyle(hwnd);
            bool alreadyLayered = (exStyle & WS_EX_LAYERED) != 0;

            uint origCk = 0;
            byte origAlpha = 255;
            uint origFlags = LWA_ALPHA;

            if (alreadyLayered)
            {
                // If GetLayeredWindowAttributes fails on an existing layered window, it uses UpdateLayeredWindow -> never touch.
                if (!_backend.TryGetLayeredAttributes(hwnd, out origCk, out origAlpha, out origFlags))
                    return;
                // Do not override WindowHider (alpha==0) or windows already more transparent than target
                if (origAlpha == 0 || origAlpha <= targetAlpha)
                    return;
            }
            else
            {
                if (!_backend.SetExStyle(hwnd, exStyle | WS_EX_LAYERED))
                    return;
            }

            if (!_backend.TrySetLayeredAttributes(hwnd, origCk, targetAlpha, LWA_ALPHA))
            {
                if (!alreadyLayered)
                {
                    _backend.SetExStyle(hwnd, exStyle & ~WS_EX_LAYERED);
                }
                return;
            }

            _dimmed[hwnd] = new DimRecord
            {
                AddedLayeredStyle = !alreadyLayered,
                OrigColorKey = origCk,
                OrigAlpha = origAlpha,
                OrigFlags = origFlags,
                AppliedAlpha = targetAlpha
            };
        }

        private void RestoreUnlocked(IntPtr hwnd)
        {
            DimRecord rec;
            if (!_dimmed.TryGetValue(hwnd, out rec))
                return;
            _dimmed.Remove(hwnd);

            if (!_backend.IsWindow(hwnd))
                return;

            // Coordinate with WindowHider: if animation currently holds window at alpha==0, leave restoration to WindowHider
            uint curCk, curFl;
            byte curA;
            if (_backend.TryGetLayeredAttributes(hwnd, out curCk, out curA, out curFl) && curA == 0)
                return;

            if (rec.AddedLayeredStyle)
            {
                _backend.TrySetLayeredAttributes(hwnd, 0, 255, LWA_ALPHA);
                long curEx = _backend.GetExStyle(hwnd);
                _backend.SetExStyle(hwnd, curEx & ~WS_EX_LAYERED);
            }
            else
            {
                _backend.TrySetLayeredAttributes(hwnd, rec.OrigColorKey, rec.OrigAlpha, rec.OrigFlags != 0 ? rec.OrigFlags : LWA_ALPHA);
            }
        }

        private void RestoreAllUnlocked()
        {
            List<IntPtr> handles = new List<IntPtr>(_dimmed.Keys);
            for (int i = 0; i < handles.Count; i++)
            {
                RestoreUnlocked(handles[i]);
            }
        }

        public void Dispose()
        {
            lock (_lock)
            {
                if (_disposed) return;
                _disposed = true;
                RestoreAllUnlocked();
            }
        }
    }
}
