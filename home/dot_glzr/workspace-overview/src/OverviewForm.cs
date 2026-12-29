using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace GlazeWorkspaceOverview
{
    internal sealed class OverviewForm : Form
    {
        [DllImport("user32.dll")] private static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] private static extern bool SetForegroundWindow(IntPtr hWnd);
        [DllImport("user32.dll")] private static extern IntPtr MonitorFromWindow(IntPtr hwnd, uint dwFlags);
        [DllImport("shcore.dll")] private static extern int GetDpiForMonitor(IntPtr hmonitor, int dpiType, out uint dpiX, out uint dpiY);
        [DllImport("dwmapi.dll")] private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

        private const int DWMWA_WINDOW_CORNER_PREFERENCE = 33;
        private const int DWMWCP_DONOTROUND = 1;
        private const int DWMWCP_ROUND = 2;

        private readonly OverviewController _controller;
        private readonly OverviewTheme _theme;
        private readonly bool _squareCorners;
        private readonly EventWaitHandle _closeSignal;
        private readonly Dictionary<string, Bitmap> _wsThumbs = new Dictionary<string, Bitmap>(StringComparer.OrdinalIgnoreCase);

        private readonly Font _fontHeader;
        private readonly Font _fontHeaderItalic;
        private readonly Font _fontBadge;
        private readonly Font _fontCardTitle;
        private readonly Font _fontRowBold;
        private readonly Font _fontRow;
        private readonly Font _fontMeta;
        private readonly Font _fontFooter;

        private readonly System.Windows.Forms.Timer _fadeTimer;
        private readonly System.Windows.Forms.Timer _signalTimer;

        private float _scale = 1.0f;
        private bool _usingDwmRound;
        private bool _shown;
        private bool _closing;
        private int _hoveredGridIdx = -1;
        private int _hoveredListIdx = -1;
        private bool _hoveredModePill;
        private int _listScroll;

        private Rectangle _headerRect;
        private Rectangle _modePillRect;
        private Rectangle _bodyRect;
        private Rectangle _listRect;
        private Rectangle _mapRect;
        private Rectangle _footerRect;
        private readonly List<Rectangle> _cardRects = new List<Rectangle>();

        public OverviewForm(
            OverviewController controller,
            OverviewTheme theme,
            bool squareCorners,
            Dictionary<string, Bitmap> liveCaptures,
            EventWaitHandle closeSignal)
        {
            _controller = controller;
            _theme = theme ?? OverviewTheme.Default();
            _squareCorners = squareCorners;
            _closeSignal = closeSignal;

            LoadCachedThumbnails(liveCaptures);

            IntPtr fg = GetForegroundWindow();
            Screen target = fg != IntPtr.Zero ? Screen.FromHandle(fg) : Screen.FromPoint(Cursor.Position);
            Rectangle wa = target.WorkingArea;
            _scale = ResolveScale(fg);

            string fam = ResolveFont();
            _fontHeader = new Font(fam, 11f, FontStyle.Regular, GraphicsUnit.Point);
            _fontHeaderItalic = new Font(fam, 11f, FontStyle.Italic, GraphicsUnit.Point);
            _fontBadge = new Font(fam, 8.5f, FontStyle.Bold, GraphicsUnit.Point);
            _fontCardTitle = new Font(fam, 10f, FontStyle.Bold, GraphicsUnit.Point);
            _fontRowBold = new Font(fam, 9.5f, FontStyle.Bold, GraphicsUnit.Point);
            _fontRow = new Font(fam, 9.5f, FontStyle.Regular, GraphicsUnit.Point);
            _fontMeta = new Font(fam, 8f, FontStyle.Regular, GraphicsUnit.Point);
            _fontFooter = new Font(fam, 8.5f, FontStyle.Regular, GraphicsUnit.Point);

            _fadeTimer = new System.Windows.Forms.Timer { Interval = 16 };
            _fadeTimer.Tick += delegate
            {
                double next = Opacity + 0.22;
                if (next >= 0.97) { Opacity = 0.97; _fadeTimer.Stop(); }
                else Opacity = next;
            };

            _signalTimer = new System.Windows.Forms.Timer { Interval = 40 };
            _signalTimer.Tick += delegate
            {
                if (_closeSignal != null && _closeSignal.WaitOne(0))
                    CloseSafely();
            };

            int w = Math.Min((int)(wa.Width * 0.84), S(1040));
            int h = Math.Min((int)(wa.Height * 0.82), S(620));
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            Bounds = new Rectangle(wa.X + (wa.Width - w) / 2, wa.Y + (wa.Height - h) / 2, w, h);
            TopMost = true;
            ShowInTaskbar = false;
            KeyPreview = true;
            DoubleBuffered = true;
            Opacity = 0.0;
            BackColor = _theme.Base;
            Text = "GlazeWM Workspace Overview";

            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
            UpdateLayout();
            ApplyCorners();
        }

        protected override CreateParams CreateParams
        {
            get
            {
                CreateParams cp = base.CreateParams;
                cp.ExStyle |= 0x00000080; // WS_EX_TOOLWINDOW
                return cp;
            }
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            Activate();
            Focus();
            try { SetForegroundWindow(Handle); } catch { }
            _shown = true;
            _fadeTimer.Start();
            _signalTimer.Start();
        }

        protected override void OnDeactivate(EventArgs e)
        {
            base.OnDeactivate(e);
            if (_shown && !_closing)
                CloseSafely();
        }

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            UpdateLayout();
            ApplyCorners();
        }

        protected override bool ProcessCmdKey(ref Message msg, Keys keyData)
        {
            string mapped = MapKey(keyData);
            if (mapped != null)
            {
                ApplyOutcome(_controller.HandleKey(mapped));
                return true;
            }
            return base.ProcessCmdKey(ref msg, keyData);
        }

        protected override void OnKeyPress(KeyPressEventArgs e)
        {
            base.OnKeyPress(e);
            if (!char.IsControl(e.KeyChar))
            {
                ApplyOutcome(_controller.HandleChar(e.KeyChar));
                e.Handled = true;
            }
        }

        protected override void OnMouseWheel(MouseEventArgs e)
        {
            base.OnMouseWheel(e);
            if (_controller.ViewMode == OverviewViewMode.List)
            {
                int step = e.Delta > 0 ? -S(44) : S(44);
                _listScroll = Math.Max(0, Math.Min(ComputeMaxListScroll(), _listScroll + step));
                Invalidate();
            }
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            bool overPill = _modePillRect.Contains(e.X, e.Y);
            bool changed = overPill != _hoveredModePill;
            _hoveredModePill = overPill;

            if (_controller.ViewMode == OverviewViewMode.Grid)
            {
                int idx = overPill ? -1 : HitTestCard(e.X, e.Y);
                if (idx != _hoveredGridIdx) { _hoveredGridIdx = idx; changed = true; }
                Cursor = (overPill || idx >= 0) ? Cursors.Hand : Cursors.Default;
                if (idx >= 0) _controller.SelectWorkspaceIndex(idx);
            }
            else
            {
                int idx = overPill ? -1 : HitTestListRow(e.X, e.Y);
                if (idx != _hoveredListIdx) { _hoveredListIdx = idx; changed = true; }
                Cursor = (overPill || idx >= 0) ? Cursors.Hand : Cursors.Default;
                if (idx >= 0) _controller.SelectWindowIndex(idx);
            }

            if (changed) Invalidate();
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            base.OnMouseDown(e);
            if (e.Button == MouseButtons.Right) { CloseSafely(); return; }
            if (e.Button != MouseButtons.Left) return;

            if (_modePillRect.Contains(e.X, e.Y))
            {
                ApplyOutcome(_controller.ToggleViewMode());
                return;
            }

            if (_controller.ViewMode == OverviewViewMode.Grid)
            {
                int idx = HitTestCard(e.X, e.Y);
                if (idx >= 0)
                {
                    _controller.SelectWorkspaceIndex(idx);
                    ApplyOutcome(new OverviewOutcome(OverviewOutcomeKind.FocusWorkspace, _controller.SelectedWorkspace));
                }
            }
            else
            {
                int idx = HitTestListRow(e.X, e.Y);
                if (idx >= 0)
                {
                    _controller.SelectWindowIndex(idx);
                    ApplyOutcome(new OverviewOutcome(OverviewOutcomeKind.FocusWindow, null, _controller.SelectedWindow));
                }
            }
        }

        private void ApplyOutcome(OverviewOutcome outcome)
        {
            if (outcome == null || outcome.Kind == OverviewOutcomeKind.None) return;

            if (outcome.Kind == OverviewOutcomeKind.Close)
            {
                CloseSafely();
                return;
            }
            if (outcome.Kind == OverviewOutcomeKind.Updated)
            {
                UpdateLayout();
                EnsureListRowVisible(_controller.SelectedWindowIndex);
                Invalidate();
                return;
            }
            if (outcome.Kind == OverviewOutcomeKind.FocusWorkspace && outcome.Workspace != null)
            {
                string wsName = outcome.Workspace.Name;
                CloseSafely();
                if (!string.Equals(wsName, _controller.Snapshot.FocusedWorkspaceName, StringComparison.OrdinalIgnoreCase))
                    GlazeIpc.SwitchWorkspaceAnimated(wsName);
                return;
            }
            if (outcome.Kind == OverviewOutcomeKind.FocusWindow && outcome.Window != null)
            {
                OverviewWindow win = outcome.Window;
                string curWs = _controller.Snapshot.FocusedWorkspaceName;
                CloseSafely();
                if (!string.Equals(win.WorkspaceName, curWs, StringComparison.OrdinalIgnoreCase))
                    GlazeIpc.SwitchWorkspaceAnimated(win.WorkspaceName);
                GlazeIpc.SendCommand("command focus --container-id " + win.Id);
                return;
            }
            if (outcome.Kind == OverviewOutcomeKind.SummonWindow && outcome.Window != null)
            {
                string curWs = _controller.Snapshot.FocusedWorkspaceName;
                if (!string.IsNullOrEmpty(curWs))
                {
                    OverviewWindow win = outcome.Window;
                    CloseSafely();
                    GlazeIpc.SendCommand("command --id " + win.Id + " move --workspace " + curWs);
                    GlazeIpc.SendCommand("command focus --container-id " + win.Id);
                }
                return;
            }
            if (outcome.Kind == OverviewOutcomeKind.StashWindow && outcome.Window != null)
            {
                GlazeIpc.SendCommand("command --id " + outcome.Window.Id + " move --workspace S");
                RefreshSnapshot();
                return;
            }
            if (outcome.Kind == OverviewOutcomeKind.CloseWindow && outcome.Window != null)
            {
                GlazeIpc.SendCommand("command --id " + outcome.Window.Id + " close");
                Thread.Sleep(60);
                RefreshSnapshot();
            }
        }

        private void RefreshSnapshot()
        {
            string json = GlazeIpc.QueryMonitors();
            if (!string.IsNullOrEmpty(json))
            {
                _controller.LoadSnapshot(OverviewParser.ParseMonitors(json));
                UpdateLayout();
                Invalidate();
            }
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;

            using (SolidBrush bg = new SolidBrush(_theme.Base))
                g.FillRectangle(bg, ClientRectangle);

            DrawHeader(g);
            if (_controller.ViewMode == OverviewViewMode.Grid)
                DrawGridBody(g);
            else
                DrawListBody(g);
            DrawFooter(g);

            float br = _squareCorners ? 0f : (_usingDwmRound ? S(8) : S(14));
            RectangleF borderRect = new RectangleF(1f, 1f, ClientSize.Width - 2.5f, ClientSize.Height - 2.5f);
            using (GraphicsPath bp = CreateRoundedRect(borderRect, br))
            using (LinearGradientBrush grad = new LinearGradientBrush(borderRect, _theme.Rose, _theme.Iris, 45f))
            using (Pen pen = new Pen(grad, Math.Max(1.6f, 2f * _scale)))
                g.DrawPath(pen, bp);
        }

        private void DrawHeader(Graphics g)
        {
            using (SolidBrush sb = new SolidBrush(_theme.Surface))
                g.FillRectangle(sb, _headerRect);
            using (Pen div = new Pen(Color.FromArgb(140, _theme.Overlay), 1f))
                g.DrawLine(div, _headerRect.Left, _headerRect.Bottom - 1, _headerRect.Right, _headerRect.Bottom - 1);

            string titleText;
            Font titleFont = _fontHeader;
            Color titleCol = _theme.Text;

            if (_controller.ViewMode == OverviewViewMode.Grid)
            {
                titleText = string.Format("Workspace Overview  \u00b7  {0} workspaces  \u00b7  {1} janelas",
                    _controller.Workspaces.Count, _controller.Snapshot.AllWindows.Count);
            }
            else
            {
                bool hasQ = !string.IsNullOrEmpty(_controller.Query);
                titleText = hasQ ? _controller.Query : "Filtrar janela, processo ou workspace...";
                titleFont = hasQ ? _fontHeader : _fontHeaderItalic;
                titleCol = hasQ ? _theme.Text : _theme.Muted;
            }

            Rectangle textRect = new Rectangle(_headerRect.Left + S(18), _headerRect.Top, _modePillRect.Left - S(28), _headerRect.Height);
            using (SolidBrush tb = new SolidBrush(titleCol))
            using (StringFormat sf = new StringFormat { LineAlignment = StringAlignment.Center, Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                g.DrawString(titleText, titleFont, tb, textRect, sf);

            // Mode toggle pill (Grid hyprexpo <-> Fuzzy Jumper)
            Color pillBg = _hoveredModePill ? Color.FromArgb(48, _theme.Rose) : _theme.Overlay;
            Color pillBd = _hoveredModePill ? _theme.Rose : Color.FromArgb(110, _theme.Muted);
            using (GraphicsPath pp = CreateRoundedRect(_modePillRect, S(8)))
            using (SolidBrush pb = new SolidBrush(pillBg))
            using (Pen ppen = new Pen(pillBd, 1f))
            {
                g.FillPath(pb, pp);
                g.DrawPath(ppen, pp);
            }
            string pillText = _controller.ViewMode == OverviewViewMode.Grid ? "Lista Fuzzy  Tab" : "Grid Expo  Tab";
            using (SolidBrush ptb = new SolidBrush(_theme.Text))
            using (StringFormat psf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                g.DrawString(pillText, _fontBadge, ptb, _modePillRect, psf);
        }

        private void DrawGridBody(Graphics g)
        {
            IList<OverviewWorkspace> list = _controller.Workspaces;
            if (list.Count == 0)
            {
                using (SolidBrush b = new SolidBrush(_theme.Muted))
                using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                    g.DrawString("Nenhum workspace ativo encontrado", _fontHeader, b, _bodyRect, sf);
                return;
            }

            for (int i = 0; i < list.Count && i < _cardRects.Count; i++)
            {
                OverviewWorkspace ws = list[i];
                Rectangle card = _cardRects[i];
                bool selected = i == _controller.SelectedWorkspaceIndex;
                bool hovered = i == _hoveredGridIdx;

                Color cardBg = selected ? _theme.Overlay : (hovered ? Color.FromArgb(180, _theme.Overlay) : _theme.Surface);
                using (GraphicsPath cp = CreateRoundedRect(card, S(12)))
                using (SolidBrush cb = new SolidBrush(cardBg))
                {
                    g.FillPath(cb, cp);
                    if (selected)
                    {
                        using (LinearGradientBrush grad = new LinearGradientBrush(card, _theme.Rose, _theme.Iris, 45f))
                        using (Pen sp = new Pen(grad, Math.Max(1.8f, 2.2f * _scale)))
                            g.DrawPath(sp, cp);
                    }
                    else
                    {
                        using (Pen bp = new Pen(Color.FromArgb(110, _theme.Muted), 1f))
                            g.DrawPath(bp, cp);
                    }
                }

                // Card header strip
                int hdrH = S(30);
                Rectangle hdr = new Rectangle(card.Left + S(10), card.Top + S(4), card.Width - S(20), hdrH);
                string wsLabel = string.Format("WS {0}  \u00b7  Mon {1}  \u00b7  {2} {3}",
                    ws.DisplayName, ws.MonitorIndex + 1, ws.Windows.Count, ws.Windows.Count == 1 ? "janela" : "janelas");
                using (SolidBrush tb = new SolidBrush(selected ? _theme.Text : _theme.Subtle))
                using (StringFormat sf = new StringFormat { LineAlignment = StringAlignment.Center, Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                    g.DrawString(wsLabel, _fontCardTitle, tb, new Rectangle(hdr.Left, hdr.Top, hdr.Width - S(62), hdr.Height), sf);

                if (ws.HasFocus)
                {
                    Rectangle badge = new Rectangle(hdr.Right - S(56), hdr.Top + S(5), S(56), S(20));
                    using (GraphicsPath bp = CreateRoundedRect(badge, S(6)))
                    using (SolidBrush bb = new SolidBrush(Color.FromArgb(50, _theme.Pine)))
                    using (SolidBrush bt = new SolidBrush(_theme.Pine))
                    using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                    {
                        g.FillPath(bb, bp);
                        g.DrawString("\u25cf ativo", _fontMeta, bt, badge, sf);
                    }
                }

                // Workspace thumbnail / vector minimap canvas
                Rectangle canvas = new Rectangle(card.Left + S(10), card.Top + hdrH + S(6), card.Width - S(20), card.Height - hdrH - S(16));
                DrawWorkspaceCanvas(g, canvas, ws, null);
            }
        }

        private void DrawListBody(Graphics g)
        {
            using (Pen div = new Pen(Color.FromArgb(120, _theme.Overlay), 1f))
                g.DrawLine(div, _listRect.Right, _listRect.Top, _listRect.Right, _listRect.Bottom);

            GraphicsState clip = g.Save();
            g.SetClip(_listRect);
            try
            {
                IList<OverviewWindow> items = _controller.FilteredWindows;
                if (items.Count == 0)
                {
                    using (SolidBrush b = new SolidBrush(_theme.Muted))
                    using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                        g.DrawString("Nenhuma janela encontrada", _fontHeader, b, _listRect, sf);
                }
                else
                {
                    int rowH = S(52);
                    int gap = S(6);
                    int pad = S(10);
                    for (int i = 0; i < items.Count; i++)
                    {
                        int y = _listRect.Top + pad + i * (rowH + gap) - _listScroll;
                        if (y + rowH < _listRect.Top || y > _listRect.Bottom) continue;
                        Rectangle row = new Rectangle(_listRect.Left + pad, y, _listRect.Width - pad * 2, rowH);
                        DrawWindowRow(g, items[i], row, i == _controller.SelectedWindowIndex, i == _hoveredListIdx);
                    }
                }
            }
            finally
            {
                g.Restore(clip);
            }

            // Right preview pane: minimap of selected window's workspace
            OverviewWindow sel = _controller.SelectedWindow;
            if (sel == null) return;
            OverviewWorkspace ws = _controller.Snapshot.FindWorkspace(sel.WorkspaceName);
            int mPad = S(16);
            int innerW = _mapRect.Width - mPad * 2;
            int canvasH = Math.Min(_mapRect.Height - S(130), (int)(innerW * 10.0 / 16.0));
            Rectangle canvas = new Rectangle(_mapRect.Left + mPad, _mapRect.Top + mPad, innerW, Math.Max(S(140), canvasH));
            if (ws != null)
                DrawWorkspaceCanvas(g, canvas, ws, sel.Id);

            int metaY = canvas.Bottom + S(14);
            using (SolidBrush tb = new SolidBrush(_theme.Text))
            using (StringFormat sf = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                g.DrawString(sel.ProcessName, _fontCardTitle, tb, new RectangleF(canvas.Left, metaY, canvas.Width, S(22)), sf);

            using (SolidBrush sb = new SolidBrush(_theme.Subtle))
            using (StringFormat sf = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                g.DrawString(sel.Title, _fontMeta, sb, new RectangleF(canvas.Left, metaY + S(24), canvas.Width, S(18)), sf);

            string info = string.Format("Workspace {0}  \u00b7  Monitor {1}  \u00b7  {2}  \u00b7  {3}x{4}",
                sel.WorkspaceDisplay, sel.MonitorIndex + 1, sel.StateType, sel.Width, sel.Height);
            using (SolidBrush fb = new SolidBrush(_theme.Foam))
            using (StringFormat sf = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                g.DrawString(info, _fontMeta, fb, new RectangleF(canvas.Left, metaY + S(48), canvas.Width, S(18)), sf);
        }

        private void DrawWindowRow(Graphics g, OverviewWindow w, Rectangle row, bool selected, bool hovered)
        {
            Color fill = selected ? _theme.Overlay : (hovered ? Color.FromArgb(145, _theme.Overlay) : _theme.Surface);
            using (GraphicsPath rp = CreateRoundedRect(row, S(9)))
            using (SolidBrush fb = new SolidBrush(fill))
            {
                g.FillPath(fb, rp);
                if (selected)
                {
                    using (Pen bp = new Pen(Color.FromArgb(185, _theme.Rose), 1.2f))
                        g.DrawPath(bp, rp);
                }
            }

            // Workspace badge pill
            Rectangle wsPill = new Rectangle(row.Left + S(10), row.Top + S(13), S(28), S(26));
            using (GraphicsPath wp = CreateRoundedRect(wsPill, S(7)))
            using (SolidBrush wb = new SolidBrush(selected ? _theme.Rose : _theme.Base))
            using (SolidBrush wt = new SolidBrush(selected ? _theme.Base : _theme.Subtle))
            using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
            {
                g.FillPath(wb, wp);
                g.DrawString(w.WorkspaceDisplay, _fontBadge, wt, wsPill, sf);
            }

            int tx = wsPill.Right + S(10);
            int tw = row.Right - tx - S(12);
            using (SolidBrush pb = new SolidBrush(selected ? _theme.Text : _theme.Subtle))
            using (StringFormat sf = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                g.DrawString(w.ProcessName + (w.HasFocus ? "  \u25cf" : ""), selected ? _fontRowBold : _fontRow, pb, new RectangleF(tx, row.Top + S(7), tw, S(20)), sf);

            using (SolidBrush tb = new SolidBrush(_theme.Muted))
            using (StringFormat sf = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                g.DrawString(w.Title, _fontMeta, tb, new RectangleF(tx, row.Bottom - S(22), tw, S(16)), sf);
        }

        private void DrawWorkspaceCanvas(Graphics g, Rectangle canvas, OverviewWorkspace ws, string highlightWindowId)
        {
            using (GraphicsPath cp = CreateRoundedRect(canvas, S(8)))
            {
                GraphicsState st = g.Save();
                g.SetClip(cp);

                Bitmap thumb;
                bool hasThumb = _wsThumbs.TryGetValue(ws.Name, out thumb) && thumb != null;
                if (hasThumb)
                {
                    g.DrawImage(thumb, canvas);
                    using (SolidBrush scrim = new SolidBrush(Color.FromArgb(65, _theme.Base)))
                        g.FillRectangle(scrim, canvas);
                }
                else
                {
                    using (LinearGradientBrush grad = new LinearGradientBrush(canvas, _theme.Base, _theme.Surface, 135f))
                        g.FillRectangle(grad, canvas);
                }

                // Draw exact GlazeWM window geometry overlay (shows every tiled/floating window clearly)
                for (int i = 0; i < ws.Windows.Count; i++)
                {
                    OverviewWindow w = ws.Windows[i];
                    if (w.Width <= 0 || w.Height <= 0) continue;

                    float rx = (float)(w.X - ws.MonitorX) / ws.MonitorWidth;
                    float ry = (float)(w.Y - ws.MonitorY) / ws.MonitorHeight;
                    float rw = (float)w.Width / ws.MonitorWidth;
                    float rh = (float)w.Height / ws.MonitorHeight;

                    RectangleF wr = new RectangleF(
                        canvas.Left + rx * canvas.Width + 2f,
                        canvas.Top + ry * canvas.Height + 2f,
                        Math.Max(14f, rw * canvas.Width - 4f),
                        Math.Max(12f, rh * canvas.Height - 4f));

                    bool isHl = !string.IsNullOrEmpty(highlightWindowId)
                        ? string.Equals(w.Id, highlightWindowId, StringComparison.Ordinal)
                        : w.HasFocus;

                    using (GraphicsPath wp = CreateRoundedRect(wr, S(5)))
                    {
                        Color winFill = hasThumb
                            ? Color.FromArgb(isHl ? 95 : 50, isHl ? _theme.Rose : _theme.Base)
                            : Color.FromArgb(isHl ? 220 : 180, isHl ? _theme.Overlay : _theme.Surface);
                        using (SolidBrush wb = new SolidBrush(winFill))
                            g.FillPath(wb, wp);
                        using (Pen wpen = new Pen(isHl ? _theme.Rose : Color.FromArgb(140, _theme.Muted), isHl ? 1.8f : 1f))
                            g.DrawPath(wpen, wp);
                    }

                    // Process pill label inside each window rect
                    if (wr.Width >= S(46) && wr.Height >= S(22))
                    {
                        RectangleF pill = new RectangleF(wr.Left + S(4), wr.Top + S(4), Math.Min(wr.Width - S(8), S(110)), S(18));
                        using (GraphicsPath pp = CreateRoundedRect(pill, S(4)))
                        using (SolidBrush pb = new SolidBrush(Color.FromArgb(195, _theme.Base)))
                        using (SolidBrush pt = new SolidBrush(isHl ? _theme.Rose : _theme.Text))
                        using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Near, LineAlignment = StringAlignment.Center, Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                        {
                            g.FillPath(pb, pp);
                            g.DrawString(" " + w.ProcessName, _fontMeta, pt, pill, sf);
                        }
                    }
                }

                g.Restore(st);
                using (Pen cb = new Pen(Color.FromArgb(110, _theme.Overlay), 1f))
                    g.DrawPath(cb, cp);
            }
        }

        private void DrawFooter(Graphics g)
        {
            using (SolidBrush fb = new SolidBrush(_theme.Surface))
                g.FillRectangle(fb, _footerRect);
            using (Pen div = new Pen(Color.FromArgb(140, _theme.Overlay), 1f))
                g.DrawLine(div, _footerRect.Left, _footerRect.Top, _footerRect.Right, _footerRect.Top);

            string hint = _controller.ViewMode == OverviewViewMode.Grid
                ? "HJKL / Setas navegar  \u00b7  1-9 pular direto  \u00b7  Enter ir  \u00b7  Tab ou digite para busca fuzzy  \u00b7  Esc sair"
                : "\u2191\u2193 / ^J^K navegar  \u00b7  Enter ir  \u00b7  ^M puxar janela  \u00b7  ^S scratchpad  \u00b7  ^X fechar  \u00b7  Tab grid";

            using (SolidBrush hb = new SolidBrush(_theme.Subtle))
            using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                g.DrawString(hint, _fontFooter, hb, _footerRect, sf);
        }

        private void UpdateLayout()
        {
            int w = ClientSize.Width;
            int h = ClientSize.Height;
            int hdrH = S(48);
            int ftrH = S(34);
            _headerRect = new Rectangle(0, 0, w, hdrH);
            _modePillRect = new Rectangle(w - S(150), S(11), S(134), S(26));
            _bodyRect = new Rectangle(0, hdrH, w, Math.Max(100, h - hdrH - ftrH));
            _footerRect = new Rectangle(0, h - ftrH, w, ftrH);

            int listW = (int)(w * 0.48);
            _listRect = new Rectangle(0, hdrH, listW, _bodyRect.Height);
            _mapRect = new Rectangle(listW, hdrH, w - listW, _bodyRect.Height);

            _cardRects.Clear();
            int n = _controller.Workspaces.Count;
            if (n > 0)
            {
                int cols = _controller.ComputeGridColumns();
                int rows = (n + cols - 1) / cols;
                int pad = S(16);
                int gap = S(14);
                int cardW = (_bodyRect.Width - pad * 2 - gap * (cols - 1)) / cols;
                int cardH = (_bodyRect.Height - pad * 2 - gap * (rows - 1)) / rows;
                for (int i = 0; i < n; i++)
                {
                    int r = i / cols;
                    int c = i % cols;
                    _cardRects.Add(new Rectangle(
                        _bodyRect.Left + pad + c * (cardW + gap),
                        _bodyRect.Top + pad + r * (cardH + gap),
                        cardW,
                        cardH));
                }
            }
        }

        private void LoadCachedThumbnails(Dictionary<string, Bitmap> liveCaptures)
        {
            if (liveCaptures != null)
            {
                foreach (KeyValuePair<string, Bitmap> kv in liveCaptures)
                {
                    if (kv.Value != null)
                        _wsThumbs[kv.Key] = kv.Value;
                }
            }

            try
            {
                string dir = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "chezmoi-theme-sync",
                    "ws-thumbs");
                if (!Directory.Exists(dir)) return;

                foreach (OverviewWorkspace ws in _controller.Workspaces)
                {
                    if (_wsThumbs.ContainsKey(ws.Name)) continue;
                    string fp = Path.Combine(dir, "ws-" + ws.Name + ".jpg");
                    if (!File.Exists(fp)) continue;
                    try
                    {
                        byte[] bytes = File.ReadAllBytes(fp);
                        using (MemoryStream ms = new MemoryStream(bytes))
                        using (Image img = Image.FromStream(ms))
                        {
                            _wsThumbs[ws.Name] = new Bitmap(img);
                        }
                    }
                    catch { }
                }
            }
            catch { }
        }

        private int HitTestCard(int x, int y)
        {
            for (int i = 0; i < _cardRects.Count; i++)
                if (_cardRects[i].Contains(x, y)) return i;
            return -1;
        }

        private int HitTestListRow(int x, int y)
        {
            if (!_listRect.Contains(x, y)) return -1;
            int rowH = S(52), gap = S(6), pad = S(10);
            int rel = y - _listRect.Top - pad + _listScroll;
            if (rel < 0) return -1;
            int idx = rel / (rowH + gap);
            if ((rel % (rowH + gap)) >= rowH || idx < 0 || idx >= _controller.FilteredWindows.Count) return -1;
            return idx;
        }

        private int ComputeMaxListScroll()
        {
            int n = _controller.FilteredWindows.Count;
            if (n == 0) return 0;
            int total = S(20) + n * S(52) + Math.Max(0, n - 1) * S(6);
            return Math.Max(0, total - _listRect.Height);
        }

        private void EnsureListRowVisible(int index)
        {
            if (index < 0) { _listScroll = 0; return; }
            int pad = S(10), rowH = S(52), stride = rowH + S(6);
            int top = pad + index * stride;
            int bot = top + rowH + pad;
            if (top - pad < _listScroll) _listScroll = Math.Max(0, top - pad);
            else if (bot > _listScroll + _listRect.Height) _listScroll = Math.Min(ComputeMaxListScroll(), bot - _listRect.Height);
        }

        private static string MapKey(Keys k)
        {
            if (k == Keys.Escape) return "Escape";
            if (k == Keys.Tab) return "Tab";
            if (k == Keys.Enter || k == Keys.Return) return "Enter";
            if (k == Keys.Up) return "Up";
            if (k == Keys.Down) return "Down";
            if (k == Keys.Left) return "Left";
            if (k == Keys.Right) return "Right";
            if (k == Keys.Back) return "Backspace";
            if (k == (Keys.Control | Keys.Back)) return "CtrlBackspace";
            if (k == (Keys.Control | Keys.J)) return "CtrlJ";
            if (k == (Keys.Control | Keys.K)) return "CtrlK";
            if (k == (Keys.Control | Keys.G)) return "CtrlG";
            if (k == (Keys.Control | Keys.M)) return "CtrlM";
            if (k == (Keys.Control | Keys.S)) return "CtrlS";
            if (k == (Keys.Control | Keys.X)) return "CtrlX";
            return null;
        }

        private void ApplyCorners()
        {
            try
            {
                int pref = _squareCorners ? DWMWCP_DONOTROUND : DWMWCP_ROUND;
                _usingDwmRound = !_squareCorners && (DwmSetWindowAttribute(Handle, DWMWA_WINDOW_CORNER_PREFERENCE, ref pref, sizeof(int)) == 0);
            }
            catch { _usingDwmRound = false; }
        }

        private GraphicsPath CreateRoundedRect(RectangleF r, float radius)
        {
            GraphicsPath p = new GraphicsPath();
            if (_squareCorners || radius <= 0.5f) { p.AddRectangle(r); return p; }
            float d = Math.Min(radius * 2f, Math.Min(r.Width, r.Height));
            p.AddArc(r.X, r.Y, d, d, 180, 90);
            p.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            p.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            p.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            p.CloseFigure();
            return p;
        }

        private static float ResolveScale(IntPtr fg)
        {
            try
            {
                if (fg != IntPtr.Zero)
                {
                    IntPtr hMon = MonitorFromWindow(fg, 2);
                    uint dx, dy;
                    if (hMon != IntPtr.Zero && GetDpiForMonitor(hMon, 0, out dx, out dy) == 0 && dx >= 96)
                        return Math.Max(1.0f, dx / 96.0f);
                }
            }
            catch { }
            return 1.0f;
        }

        private static string ResolveFont()
        {
            string[] cands = { "JetBrainsMono Nerd Font", "Inter", "JetBrains Mono", "Segoe UI" };
            for (int i = 0; i < cands.Length; i++)
            {
                try
                {
                    using (Font f = new Font(cands[i], 10f, FontStyle.Regular, GraphicsUnit.Point))
                        if (string.Equals(f.Name, cands[i], StringComparison.OrdinalIgnoreCase)) return cands[i];
                }
                catch { }
            }
            return FontFamily.GenericSansSerif.Name;
        }

        private int S(int px) { return (int)Math.Round(px * _scale); }

        private void CloseSafely()
        {
            if (_closing) return;
            _closing = true;
            _fadeTimer.Stop();
            _signalTimer.Stop();
            Close();
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                _fadeTimer.Dispose();
                _signalTimer.Dispose();
                _fontHeader.Dispose();
                _fontHeaderItalic.Dispose();
                _fontBadge.Dispose();
                _fontCardTitle.Dispose();
                _fontRowBold.Dispose();
                _fontRow.Dispose();
                _fontMeta.Dispose();
                _fontFooter.Dispose();
                foreach (Bitmap b in _wsThumbs.Values)
                    if (b != null) b.Dispose();
                _wsThumbs.Clear();
            }
            base.Dispose(disposing);
        }
    }
}
