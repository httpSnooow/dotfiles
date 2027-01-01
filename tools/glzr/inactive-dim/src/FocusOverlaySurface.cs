using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace GlazeInactiveDim
{
    internal sealed class FocusOverlaySurface : Form
    {
        private const int Layered = 0x80000, Transparent = 0x20, NoActivate = 0x8000000, ToolWindow = 0x80;

        public FocusOverlaySurface()
        {
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            AutoScaleMode = AutoScaleMode.None;
            ShowInTaskbar = false;
            TopMost = true;
        }

        protected override bool ShowWithoutActivation { get { return true; } }

        protected override CreateParams CreateParams
        {
            get
            {
                CreateParams p = base.CreateParams;
                p.ExStyle |= Layered | Transparent | NoActivate | ToolWindow;
                return p;
            }
        }

        public void DrawPulse(Rectangle bounds, Color color, double strength)
        {
            if (strength <= 0)
            {
                if (Visible) Hide();
                return;
            }
            Bounds = bounds;
            BackColor = color;
            Opacity = strength;
            if (!Visible) Show();
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct Blend { public byte Op, Flags, Alpha, Format; }

        [DllImport("user32.dll")]
        private static extern bool UpdateLayeredWindow(IntPtr hwnd, IntPtr destDc, ref Point dest,
            ref Size size, IntPtr sourceDc, ref Point origin, int key, ref Blend blend, int flags);
        [DllImport("gdi32.dll")] private static extern IntPtr CreateCompatibleDC(IntPtr dc);
        [DllImport("gdi32.dll")] private static extern bool DeleteDC(IntPtr dc);
        [DllImport("gdi32.dll")] private static extern bool DeleteObject(IntPtr obj);
        [DllImport("gdi32.dll")] private static extern IntPtr SelectObject(IntPtr dc, IntPtr obj);

        private Color markerColor;
        private Size markerSize;

        public void DrawMarker(Rectangle bounds, Color color)
        {
            if (bounds.IsEmpty)
            {
                if (Visible) Hide();
                return;
            }
            if (markerSize != bounds.Size || markerColor != color || !Visible)
            {
                Bounds = bounds;
                if (!PaintMarker(bounds, color))
                {
                    if (Visible) Hide();
                    return;
                }
                markerSize = bounds.Size;
                markerColor = color;
            }
            if (Location != bounds.Location) Location = bounds.Location;
            if (!Visible) Show();
        }

        private bool PaintMarker(Rectangle bounds, Color color)
        {
            int w = bounds.Width, h = bounds.Height;
            using (var image = new Bitmap(w, h, PixelFormat.Format32bppPArgb))
            using (var path = new GraphicsPath())
            using (var brush = new SolidBrush(color))
            {
                path.AddArc(0, 0, h, h, 90, 180);
                path.AddArc(w - h, 0, h, h, 270, 180);
                path.CloseFigure();
                using (Graphics g = Graphics.FromImage(image))
                {
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    g.PixelOffsetMode = PixelOffsetMode.Half;
                    g.FillPath(brush, path);
                }
                IntPtr bitmap = image.GetHbitmap(Color.FromArgb(0));
                IntPtr dc = CreateCompatibleDC(IntPtr.Zero);
                IntPtr old = SelectObject(dc, bitmap);
                try
                {
                    Point dest = bounds.Location, origin = Point.Empty;
                    Size size = bounds.Size;
                    Blend blend = new Blend { Alpha = 255, Format = 1 };
                    return UpdateLayeredWindow(Handle, IntPtr.Zero, ref dest, ref size, dc, ref origin, 0, ref blend, 2);
                }
                finally
                {
                    SelectObject(dc, old);
                    DeleteDC(dc);
                    DeleteObject(bitmap);
                }
            }
        }
    }
}
