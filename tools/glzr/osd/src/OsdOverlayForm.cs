using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace GlazeOsd
{
    public enum OsdKind
    {
        Volume,
        Brightness,
        Mic,
        CapsLock,
        Mode,
        Dnd,
        NightLight
    }

    public sealed class OsdOverlayForm : Form
    {
        private const int WsExLayered = 0x00080000;
        private const int WsExTransparent = 0x00000020;
        private const int WsExToolWindow = 0x00000080;
        private const int WsExNoActivate = 0x08000000;
        private const int WsExTopMost = 0x00000008;
        private const int SwShowNoActivate = 4;
        private const uint SwpNoActivate = 0x0010;
        private const uint SwpNoMove = 0x0002;
        private const uint SwpNoSize = 0x0001;
        private const uint SwpShowWindow = 0x0040;
        private const int UlwAlpha = 0x02;
        private const byte AcSrcOver = 0x00;
        private const byte AcSrcAlpha = 0x01;
        private static readonly IntPtr HwndTopMost = new IntPtr(-1);

        private const int BaseWidth = 256;
        private const int BaseHeight = 44;
        private const int TopOffsetLogical = 56; // clears YASB (10px pad + 30px bar) + GlazeWM outer gap + border
        private const double FadeInMs = 95.0;
        private const double HoldMs = 1350.0;
        private const double FadeOutMs = 220.0;

        private readonly Timer _animTimer;
        private readonly Stopwatch _clock = Stopwatch.StartNew();

        private OsdTheme _theme;
        private bool _isSquare;
        private OsdKind _kind = OsdKind.Volume;
        private int _targetPercent;
        private float _displayPercent;
        private bool _muted;
        private string _statusLabel = string.Empty;
        private bool _isStatusOnly;
        private string _customValueText = string.Empty;

        private bool _visibleState;
        private double _showStartMs;
        private double _lastUpdateMs;
        private double _currentAlpha;

        public event Action<int> HotkeyPressed;

        public OsdOverlayForm(OsdTheme initialTheme, bool isSquare)
        {
            _theme = initialTheme ?? OsdTheme.Default();
            _isSquare = isSquare;

            FormBorderStyle = FormBorderStyle.None;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            TopMost = true;
            Width = BaseWidth;
            Height = BaseHeight;

            _animTimer = new Timer();
            _animTimer.Interval = 16;
            _animTimer.Tick += OnAnimTick;
        }

        protected override CreateParams CreateParams
        {
            get
            {
                CreateParams cp = base.CreateParams;
                cp.ExStyle |= WsExLayered | WsExTransparent | WsExToolWindow | WsExNoActivate | WsExTopMost;
                return cp;
            }
        }

        protected override bool ShowWithoutActivation
        {
            get { return true; }
        }

        protected override void WndProc(ref Message m)
        {
            const int WmHotkey = 0x0312;
            const int WmMouseActivate = 0x0021;
            const int MaNoActivate = 3;

            if (m.Msg == WmMouseActivate)
            {
                m.Result = new IntPtr(MaNoActivate);
                return;
            }
            if (m.Msg == WmHotkey)
            {
                Action<int> handler = HotkeyPressed;
                if (handler != null)
                    handler(m.WParam.ToInt32());
                return;
            }
            base.WndProc(ref m);
        }

        public void UpdateTheme(OsdTheme theme, bool isSquare)
        {
            _theme = theme ?? OsdTheme.Default();
            _isSquare = isSquare;
            if (_visibleState)
                RenderFrame((byte)Math.Round(_currentAlpha * 255.0));
        }

        public void ShowOsd(OsdKind kind, int percent, bool muted, string customValueText = "")
        {
            if (IsDisposed) return;
            percent = OsdTheme.ClampPercent(percent);

            bool wasHidden = !_visibleState;
            _kind = kind;
            _targetPercent = percent;
            _muted = muted;
            _isStatusOnly = false;
            _statusLabel = string.Empty;
            _customValueText = customValueText ?? string.Empty;

            if (wasHidden)
            {
                _displayPercent = percent;
                _showStartMs = _clock.Elapsed.TotalMilliseconds;
                _currentAlpha = 0.0;
                PositionOnActiveMonitor();
                ShowWindow(Handle, SwShowNoActivate);
                SetWindowPos(Handle, HwndTopMost, 0, 0, 0, 0, SwpNoActivate | SwpNoMove | SwpNoSize | SwpShowWindow);
                _visibleState = true;
            }

            _lastUpdateMs = _clock.Elapsed.TotalMilliseconds;
            if (!_animTimer.Enabled)
                _animTimer.Start();
            RenderFrame((byte)Math.Round(Math.Max(0.15, _currentAlpha) * 255.0));
        }

        public void ShowStatusOsd(OsdKind kind, string label, bool alertState)
        {
            if (IsDisposed) return;

            bool wasHidden = !_visibleState;
            _kind = kind;
            _muted = alertState;
            _isStatusOnly = true;
            _statusLabel = label ?? string.Empty;

            if (wasHidden)
            {
                _showStartMs = _clock.Elapsed.TotalMilliseconds;
                _currentAlpha = 0.0;
                PositionOnActiveMonitor();
                ShowWindow(Handle, SwShowNoActivate);
                SetWindowPos(Handle, HwndTopMost, 0, 0, 0, 0, SwpNoActivate | SwpNoMove | SwpNoSize | SwpShowWindow);
                _visibleState = true;
            }

            _lastUpdateMs = _clock.Elapsed.TotalMilliseconds;
            if (!_animTimer.Enabled)
                _animTimer.Start();
            RenderFrame((byte)Math.Round(Math.Max(0.15, _currentAlpha) * 255.0));
        }

        private void OnAnimTick(object sender, EventArgs e)
        {
            double now = _clock.Elapsed.TotalMilliseconds;
            double sinceShow = now - _showStartMs;
            double sinceUpdate = now - _lastUpdateMs;

            // Smooth bar interpolation
            float diff = _targetPercent - _displayPercent;
            if (Math.Abs(diff) < 0.25f)
                _displayPercent = _targetPercent;
            else
                _displayPercent += diff * 0.35f;

            // Alpha envelope: fade-in -> hold -> fade-out
            if (sinceUpdate > HoldMs)
            {
                double tOut = (sinceUpdate - HoldMs) / FadeOutMs;
                if (tOut >= 1.0)
                {
                    _currentAlpha = 0.0;
                    _visibleState = false;
                    _animTimer.Stop();
                    Hide();
                    return;
                }
                double eased = 1.0 - tOut;
                _currentAlpha = eased * eased;
            }
            else if (sinceShow < FadeInMs)
            {
                double tIn = sinceShow / FadeInMs;
                _currentAlpha = 1.0 - Math.Pow(1.0 - tIn, 3.0);
            }
            else
            {
                _currentAlpha = 1.0;
            }

            RenderFrame((byte)Math.Round(Math.Max(0.0, Math.Min(1.0, _currentAlpha)) * 255.0));
        }

        private void PositionOnActiveMonitor()
        {
            Screen target = Screen.PrimaryScreen;
            try
            {
                IntPtr fg = GetForegroundWindow();
                if (fg != IntPtr.Zero)
                    target = Screen.FromHandle(fg);
            }
            catch
            {
            }

            Rectangle bounds = target.Bounds;
            float scale = GetScaleFactor();
            int w = (int)Math.Round(BaseWidth * scale);
            int h = (int)Math.Round(BaseHeight * scale);
            int topY = bounds.Top + (int)Math.Round(TopOffsetLogical * scale);
            int leftX = bounds.Left + (bounds.Width - w) / 2;

            Width = w;
            Height = h;
            Left = leftX;
            Top = topY;
        }

        private float GetScaleFactor()
        {
            try
            {
                using (Graphics g = Graphics.FromHwnd(Handle))
                {
                    return Math.Max(1.0f, g.DpiX / 96.0f);
                }
            }
            catch
            {
                return 1.0f;
            }
        }

        private void RenderFrame(byte masterAlpha)
        {
            if (Width <= 0 || Height <= 0 || !IsHandleCreated) return;
            float scale = GetScaleFactor();

            using (Bitmap bmp = new Bitmap(Width, Height, PixelFormat.Format32bppPArgb))
            {
                using (Graphics g = Graphics.FromImage(bmp))
                {
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
                    g.Clear(Color.Transparent);

                    float radius = _isSquare ? 0f : 10f * scale;
                    RectangleF pillRect = new RectangleF(0.5f, 0.5f, Width - 1f, Height - 1f);

                    int bgAlpha = _theme.IsSolid ? 255 : 238;
                    Color bgCol = Color.FromArgb(bgAlpha, _theme.Surface);
                    Color borderCol = Color.FromArgb(190, _theme.Overlay);

                    using (GraphicsPath path = CreateRoundedRect(pillRect, radius))
                    using (SolidBrush bgBrush = new SolidBrush(bgCol))
                    using (Pen borderPen = new Pen(borderCol, 1f * scale))
                    {
                        g.FillPath(bgBrush, path);
                        g.DrawPath(borderPen, path);
                    }

                    if (_isStatusOnly)
                    {
                        Color badgeAccent = ResolveStatusAccent();
                        string statusGlyph = ResolveGlyph();
                        float sPadX = 16f * scale;
                        float sIconW = 24f * scale;
                        float sGap = 8f * scale;

                        using (Font iconFont = CreatePreferredFont(new[] { "JetBrainsMono NFP", "JetBrainsMono NF", "Segoe Fluent Icons", "Segoe UI" }, 14f * scale, FontStyle.Regular))
                        using (SolidBrush iconBrush = new SolidBrush(badgeAccent))
                        using (StringFormat isf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                        {
                            RectangleF iconRect = new RectangleF(sPadX, 0f, sIconW, Height);
                            g.DrawString(statusGlyph, iconFont, iconBrush, iconRect, isf);
                        }

                        using (Font textFont = CreatePreferredFont(new[] { "JetBrainsMono NFP", "Inter", "Segoe UI" }, 11.5f * scale, FontStyle.Bold))
                        using (SolidBrush textBrush = new SolidBrush(_muted ? badgeAccent : _theme.Text))
                        using (StringFormat tsf = new StringFormat { Alignment = StringAlignment.Near, LineAlignment = StringAlignment.Center, FormatFlags = StringFormatFlags.NoWrap })
                        {
                            RectangleF txtRect = new RectangleF(sPadX + sIconW + sGap, 0f, Width - (sPadX * 2f + sIconW + sGap), Height);
                            g.DrawString(_statusLabel, textFont, textBrush, txtRect, tsf);
                        }
                    }
                    else
                    {
                        // Layout: [icon 24px] [gap 10px] [bar flex] [gap 10px] [label 36-46px]
                        float padX = 14f * scale;
                        float iconBoxW = 22f * scale;
                        float labelBoxW = (string.IsNullOrEmpty(_customValueText) ? 36f : 48f) * scale;
                        float gap = 10f * scale;
                        float barX = padX + iconBoxW + gap;
                        float barW = Math.Max(40f * scale, Width - barX - gap - labelBoxW - padX);
                        float barH = 6f * scale;
                        float barY = (Height - barH) / 2f;
                        float barRadius = _isSquare ? 0f : barH / 2f;

                        Color accentCol = _muted
                            ? _theme.Love
                            : ((_kind == OsdKind.Brightness || _kind == OsdKind.NightLight) ? _theme.Gold : _theme.Rose);

                        // Icon
                        string glyph = ResolveGlyph();
                        using (Font iconFont = CreatePreferredFont(new[] { "JetBrainsMono NFP", "JetBrainsMono NF", "Segoe Fluent Icons", "Segoe UI" }, 13.5f * scale, FontStyle.Regular))
                        using (SolidBrush iconBrush = new SolidBrush(_muted ? _theme.Love : accentCol))
                        using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                        {
                            RectangleF iconRect = new RectangleF(padX, 0f, iconBoxW, Height);
                            g.DrawString(glyph, iconFont, iconBrush, iconRect, sf);
                        }

                        // Progress track
                        RectangleF trackRect = new RectangleF(barX, barY, barW, barH);
                        using (GraphicsPath trackPath = CreateRoundedRect(trackRect, barRadius))
                        using (SolidBrush trackBrush = new SolidBrush(Color.FromArgb(200, _theme.Overlay)))
                        {
                            g.FillPath(trackBrush, trackPath);
                        }

                        // Progress fill
                        float fillRatio = _muted ? 0f : Math.Max(0f, Math.Min(1f, _displayPercent / 100f));
                        float fillW = barW * fillRatio;
                        if (fillW >= 1.5f)
                        {
                            RectangleF fillRect = new RectangleF(barX, barY, fillW, barH);
                            using (GraphicsPath fillPath = CreateRoundedRect(fillRect, Math.Min(barRadius, fillW / 2f)))
                            using (SolidBrush fillBrush = new SolidBrush(accentCol))
                            {
                                g.FillPath(fillBrush, fillPath);
                            }
                        }

                        // Percentage / Muted / Custom (e.g. 4200K) text
                        string pctText = !string.IsNullOrEmpty(_customValueText)
                            ? _customValueText
                            : (_muted ? "mute" : (Math.Round(_displayPercent).ToString() + "%"));
                        using (Font textFont = CreatePreferredFont(new[] { "JetBrainsMono NFP", "Inter", "Segoe UI" }, 9.5f * scale, FontStyle.Bold))
                        using (SolidBrush textBrush = new SolidBrush(_muted ? _theme.Muted : _theme.Text))
                        using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Far, LineAlignment = StringAlignment.Center })
                        {
                            RectangleF labelRect = new RectangleF(barX + barW + gap, 0f, labelBoxW, Height);
                            g.DrawString(pctText, textFont, textBrush, labelRect, sf);
                        }
                    }
                }

                ApplyLayeredBitmap(bmp, masterAlpha);
            }
        }

        private Color ResolveStatusAccent()
        {
            if (_kind == OsdKind.Mic)
                return _muted ? _theme.Love : _theme.Pine;
            if (_kind == OsdKind.CapsLock)
                return _muted ? _theme.Gold : _theme.Subtle;
            if (_kind == OsdKind.Mode)
                return _muted ? _theme.Iris : _theme.Pine;
            if (_kind == OsdKind.Dnd)
                return _muted ? _theme.Iris : _theme.Pine;
            if (_kind == OsdKind.NightLight)
                return _muted ? _theme.Gold : _theme.Pine;
            return _theme.Rose;
        }

        private string ResolveGlyph()
        {
            if (_kind == OsdKind.Brightness)
                return "\uf185";
            if (_kind == OsdKind.NightLight)
                return _muted || _targetPercent > 0 ? "\uf186" : "\uf185";
            if (_kind == OsdKind.Mic)
                return _muted ? "\uf131" : "\uf130";
            if (_kind == OsdKind.CapsLock)
                return "\uf062";
            if (_kind == OsdKind.Mode)
                return "\uf013";
            if (_kind == OsdKind.Dnd)
                return _muted ? "\uf1f6" : "\uf0f3";
            if (_muted || _targetPercent <= 0)
                return "\uf026";
            if (_targetPercent < 50)
                return "\uf027";
            return "\uf028";
        }

        private static Font CreatePreferredFont(string[] names, float sizePx, FontStyle style)
        {
            foreach (string name in names)
            {
                try
                {
                    Font f = new Font(name, sizePx, style, GraphicsUnit.Pixel);
                    if (string.Equals(f.Name, name, StringComparison.OrdinalIgnoreCase))
                        return f;
                    f.Dispose();
                }
                catch
                {
                }
            }
            return new Font(SystemFonts.MessageBoxFont.FontFamily, sizePx, style, GraphicsUnit.Pixel);
        }

        private static GraphicsPath CreateRoundedRect(RectangleF r, float radius)
        {
            GraphicsPath p = new GraphicsPath();
            if (radius <= 0.5f)
            {
                p.AddRectangle(r);
                return p;
            }
            float d = Math.Min(radius * 2f, Math.Min(r.Width, r.Height));
            p.AddArc(r.X, r.Y, d, d, 180, 90);
            p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            p.CloseFigure();
            return p;
        }

        private void ApplyLayeredBitmap(Bitmap bmp, byte alpha)
        {
            IntPtr screenDc = GetDC(IntPtr.Zero);
            IntPtr memDc = CreateCompatibleDC(screenDc);
            IntPtr hBmp = IntPtr.Zero;
            IntPtr oldBmp = IntPtr.Zero;
            try
            {
                hBmp = bmp.GetHbitmap(Color.FromArgb(0));
                oldBmp = SelectObject(memDc, hBmp);

                Size size = new Size(bmp.Width, bmp.Height);
                Point srcPt = new Point(0, 0);
                Point topPos = new Point(Left, Top);
                BlendFunction blend = new BlendFunction
                {
                    BlendOp = AcSrcOver,
                    BlendFlags = 0,
                    SourceConstantAlpha = alpha,
                    AlphaFormat = AcSrcAlpha
                };

                UpdateLayeredWindow(Handle, screenDc, ref topPos, ref size, memDc, ref srcPt, 0, ref blend, UlwAlpha);
            }
            finally
            {
                if (oldBmp != IntPtr.Zero) SelectObject(memDc, oldBmp);
                if (hBmp != IntPtr.Zero) DeleteObject(hBmp);
                DeleteDC(memDc);
                ReleaseDC(IntPtr.Zero, screenDc);
            }
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                _animTimer.Stop();
                _animTimer.Dispose();
            }
            base.Dispose(disposing);
        }

        [StructLayout(LayoutKind.Sequential, Pack = 1)]
        private struct BlendFunction
        {
            public byte BlendOp;
            public byte BlendFlags;
            public byte SourceConstantAlpha;
            public byte AlphaFormat;
        }

        [DllImport("user32.dll")]
        private static extern IntPtr GetForegroundWindow();

        [DllImport("user32.dll")]
        private static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);

        [DllImport("user32.dll")]
        private static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int x, int y, int cx, int cy, uint uFlags);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern IntPtr GetDC(IntPtr hWnd);

        [DllImport("user32.dll")]
        private static extern int ReleaseDC(IntPtr hWnd, IntPtr hDC);

        [DllImport("gdi32.dll", SetLastError = true)]
        private static extern IntPtr CreateCompatibleDC(IntPtr hDC);

        [DllImport("gdi32.dll", SetLastError = true)]
        private static extern bool DeleteDC(IntPtr hdc);

        [DllImport("gdi32.dll", SetLastError = true)]
        private static extern IntPtr SelectObject(IntPtr hDC, IntPtr hObject);

        [DllImport("gdi32.dll", SetLastError = true)]
        private static extern bool DeleteObject(IntPtr hObject);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool UpdateLayeredWindow(
            IntPtr hwnd,
            IntPtr hdcDst,
            ref Point pptDst,
            ref Size psize,
            IntPtr hdcSrc,
            ref Point pptSrc,
            int crKey,
            ref BlendFunction pblend,
            int dwFlags);
    }
}
