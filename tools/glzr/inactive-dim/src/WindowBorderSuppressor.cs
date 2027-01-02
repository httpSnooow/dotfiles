using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace GlazeInactiveDim
{
    public interface IWindowBorderBackend
    {
        bool IsWindow(IntPtr hwnd);
        bool SetBorderColor(IntPtr hwnd, uint color);
    }

    public sealed class Win32WindowBorderBackend : IWindowBorderBackend
    {
        private const int DWMWA_BORDER_COLOR = 34;

        [DllImport("user32.dll")]
        private static extern bool IsWindow(IntPtr hWnd);

        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref uint pvAttribute, int cbAttribute);

        bool IWindowBorderBackend.IsWindow(IntPtr hwnd) { return IsWindow(hwnd); }

        public bool SetBorderColor(IntPtr hwnd, uint color)
        {
            if (hwnd == IntPtr.Zero) return false;
            uint value = color;
            return DwmSetWindowAttribute(hwnd, DWMWA_BORDER_COLOR, ref value, sizeof(uint)) == 0;
        }
    }

    public sealed class WindowBorderSuppressor : IDisposable
    {
        public const uint ColorNone = 0xFFFFFFFEu;
        public const uint ColorDefault = 0xFFFFFFFFu;

        private readonly IWindowBorderBackend _backend;
        private readonly HashSet<IntPtr> _suppressed = new HashSet<IntPtr>();
        private readonly object _lock = new object();
        private bool _disposed;

        public WindowBorderSuppressor(IWindowBorderBackend backend)
        {
            _backend = backend ?? new Win32WindowBorderBackend();
        }

        public int SuppressedCount
        {
            get { lock (_lock) { return _suppressed.Count; } }
        }

        public void Reconcile(List<DimWindowNode> visibleWindows, bool hideNativeBorders)
        {
            lock (_lock)
            {
                if (_disposed)
                    return;

                if (!hideNativeBorders)
                {
                    RestoreAllUnlocked();
                    return;
                }

                PruneDeadUnlocked();
                if (visibleWindows == null)
                    return;

                for (int i = 0; i < visibleWindows.Count; i++)
                {
                    DimWindowNode w = visibleWindows[i];
                    if (w == null || w.Handle == IntPtr.Zero || !w.IsShown || w.IsMinimized || w.IsFullscreen)
                        continue;
                    if (!_backend.IsWindow(w.Handle))
                        continue;

                    if (_backend.SetBorderColor(w.Handle, ColorNone))
                        _suppressed.Add(w.Handle);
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

        private void PruneDeadUnlocked()
        {
            if (_suppressed.Count == 0)
                return;

            List<IntPtr> dead = null;
            foreach (IntPtr h in _suppressed)
            {
                if (!_backend.IsWindow(h))
                {
                    if (dead == null) dead = new List<IntPtr>();
                    dead.Add(h);
                }
            }
            if (dead != null)
            {
                for (int i = 0; i < dead.Count; i++)
                    _suppressed.Remove(dead[i]);
            }
        }

        private void RestoreAllUnlocked()
        {
            if (_suppressed.Count == 0)
                return;

            List<IntPtr> handles = new List<IntPtr>(_suppressed);
            _suppressed.Clear();
            for (int i = 0; i < handles.Count; i++)
            {
                if (_backend.IsWindow(handles[i]))
                    _backend.SetBorderColor(handles[i], ColorDefault);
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
