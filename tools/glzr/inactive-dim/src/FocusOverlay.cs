using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Timer = System.Windows.Forms.Timer;

namespace GlazeInactiveDim
{
    internal sealed class FocusOverlay : IDisposable
    {
        [StructLayout(LayoutKind.Sequential)]
        private struct Bounds
        {
            public int Left, Top, Right, Bottom;
            public Rectangle Area { get { return Rectangle.FromLTRB(Left, Top, Right, Bottom); } }
        }

        [DllImport("user32.dll")] private static extern IntPtr SetThreadDpiAwarenessContext(IntPtr value);
        [DllImport("user32.dll")] private static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] private static extern int GetDpiForWindow(IntPtr hwnd);
        [DllImport("user32.dll")] private static extern bool IsWindowVisible(IntPtr hwnd);
        [DllImport("user32.dll")] private static extern bool IsIconic(IntPtr hwnd);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetClassName(IntPtr hwnd, StringBuilder name, int length);
        [DllImport("dwmapi.dll")]
        private static extern int DwmGetWindowAttribute(IntPtr hwnd, int attr, out Bounds bounds, int size);
        [DllImport("dwmapi.dll")]
        private static extern int DwmGetWindowAttribute(IntPtr hwnd, int attr, out int cloaked, int size);

        private static readonly string PalettePath = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".config", "colors", "palette.yaml");
        private readonly Stopwatch clock = Stopwatch.StartNew();
        private readonly CancellationToken token;
        private readonly Thread thread;
        private volatile bool stopping;
        private FocusOptions options;
        private Color color = SystemColors.Highlight;
        private DateTime lastPalette;
        private long nextRefresh;
        private IntPtr previous;
        private Rectangle current, origin;
        private long started;

        private FocusOverlay(CancellationToken token)
        {
            this.token = token;
            thread = new Thread(Run) { IsBackground = true, Name = "Focus indicator" };
            thread.SetApartmentState(ApartmentState.STA);
            thread.Start();
        }

        public static IDisposable Start(CancellationToken token)
        {
            return new FocusOverlay(token);
        }

        public void Dispose()
        {
            stopping = true;
            thread.Join(1200);
        }

        private void Run()
        {
            SetThreadDpiAwarenessContext(new IntPtr(-4));
            using (var timer = new Timer { Interval = 1 })
            using (var marker = new FocusOverlaySurface())
            using (var pulse = new FocusOverlaySurface())
            {
                timer.Tick += delegate
                {
                    if (stopping || token.IsCancellationRequested)
                    {
                        Application.ExitThread();
                        return;
                    }
                    timer.Interval = Tick(marker, pulse);
                };
                timer.Start();
                Application.Run();
            }
        }

        private void RefreshOptions(long now)
        {
            if (now < nextRefresh) return;
            nextRefresh = now + 500;
            string oldKey = options == null ? null : options.Color;
            options = FocusOptions.Load();
            try
            {
                FileInfo palette = new FileInfo(PalettePath);
                if (oldKey == options.Color && palette.LastWriteTimeUtc == lastPalette) return;
                if (!palette.Exists || palette.Length > 256 * 1024) return;
                color = FocusOverlayLayout.Accent(File.ReadAllText(PalettePath), options.Color);
                lastPalette = palette.LastWriteTimeUtc;
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
            catch (System.Text.RegularExpressions.RegexMatchTimeoutException) { }
        }

        private static bool TryWindow(IntPtr hwnd, out Rectangle window, out Rectangle work)
        {
            window = work = Rectangle.Empty;
            Bounds bounds;
            int cloaked;
            if (hwnd == IntPtr.Zero || !IsWindowVisible(hwnd) || IsIconic(hwnd)
                || DwmGetWindowAttribute(hwnd, 14, out cloaked, 4) != 0 || cloaked != 0
                || DwmGetWindowAttribute(hwnd, 9, out bounds, 16) != 0) return false;

            var name = new StringBuilder(128);
            GetClassName(hwnd, name, name.Capacity);
            Screen screen = Screen.FromHandle(hwnd);
            window = bounds.Area;
            work = screen.WorkingArea;
            return FocusOverlayLayout.Eligible(name.ToString(), screen.Bounds, window);
        }

        private int Tick(FocusOverlaySurface marker, FocusOverlaySurface pulse)
        {
            long now = clock.ElapsedMilliseconds;
            RefreshOptions(now);
            bool draw = options.Marker == "pill" || options.Marker == "dot";
            bool active = draw || (options.Pulse && options.Duration > 0);
            IntPtr hwnd = GetForegroundWindow();
            Rectangle window, work;
            if (!active || !TryWindow(hwnd, out window, out work))
            {
                previous = IntPtr.Zero;
                current = Rectangle.Empty;
                marker.DrawMarker(current, color);
                pulse.DrawPulse(current, color, 0);
                return active ? 60 : 500;
            }

            if (hwnd != previous)
            {
                origin = current;
                started = now;
                previous = hwnd;
            }

            long elapsed = now - started;
            double progress = FocusOverlayLayout.Progress(elapsed, options.Duration);
            current = draw ? Position(hwnd, window, work, progress) : Rectangle.Empty;
            marker.DrawMarker(current, color);
            double strength = options.Pulse && progress < 1
                ? 0.10 * Math.Sin(Math.PI * elapsed / options.Duration) : 0;
            pulse.DrawPulse(Rectangle.Intersect(window, work), color, strength);
            return progress < 1 ? 15 : 50;
        }

        private Rectangle Position(IntPtr hwnd, Rectangle window, Rectangle work, double progress)
        {
            int dpi = GetDpiForWindow(hwnd);
            Rectangle target = FocusOverlayLayout.Marker(window, work, dpi > 0 ? dpi : 96,
                options.Position == "bottom", options.Marker == "dot", options.Width, options.Thickness);
            if (progress >= 1 || origin.IsEmpty || !work.Contains(origin)) return target;
            target.X = origin.X + (int)Math.Round((target.X - origin.X) * progress);
            target.Y = origin.Y + (int)Math.Round((target.Y - origin.Y) * progress);
            return target;
        }
    }
}
