using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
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
        [DllImport("user32.dll")] private static extern bool BringWindowToTop(IntPtr hWnd);
        [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
        [DllImport("kernel32.dll")] private static extern uint GetCurrentThreadId();
        [DllImport("user32.dll")] private static extern bool AttachThreadInput(uint idAttach, uint idAttachTo, bool fAttach);
        [DllImport("user32.dll")] private static extern IntPtr MonitorFromWindow(IntPtr hwnd, uint dwFlags);
        [DllImport("shcore.dll")] private static extern int GetDpiForMonitor(IntPtr hmonitor, int dpiType, out uint dpiX, out uint dpiY);

        private readonly string _moduleDir;
        private readonly string _themePath;
        private readonly string _cornersPath;
        private readonly string _glazeConfigPath;
        private readonly bool _residentMode;
        private readonly EventWaitHandle _standaloneCloseSignal;

        private readonly OverviewController _controller;
        private OverviewTheme _theme;
        private bool _squareCorners;
        private List<WorkspaceTopologySlot> _topology;
        private DateTime _themeWriteUtc = DateTime.MinValue;
        private DateTime _cornersWriteUtc = DateTime.MinValue;
        private DateTime _glazeCfgWriteUtc = DateTime.MinValue;

        private WallpaperAssets _wallpaper;
        private Bitmap _cachedBackdrop;
        private Size _cachedBackdropSize;
        private int _cachedBackdropThemeArgb;
        private bool _cachedBackdropIsSolid;
        private Point _openMousePos;
        private readonly Dictionary<string, Bitmap> _wsThumbs = new Dictionary<string, Bitmap>(StringComparer.OrdinalIgnoreCase);
        private readonly Dictionary<string, Bitmap> _appIcons = new Dictionary<string, Bitmap>(StringComparer.OrdinalIgnoreCase);

        private Font _fontTitle;
        private Font _fontSearch;
        private Font _fontSearchItalic;
        private Font _fontSection;
        private Font _fontBadge;
        private Font _fontCardTitle;
        private Font _fontCardMeta;
        private Font _fontRowBold;
        private Font _fontRow;
        private Font _fontMeta;
        private Font _fontKeycap;
        private Font _fontEmptyNum;

        private readonly System.Windows.Forms.Timer _animTimer;
        private readonly System.Windows.Forms.Timer _caretTimer;
        private readonly System.Windows.Forms.Timer _signalTimer;
        private readonly Stopwatch _animWatch = new Stopwatch();
        private readonly Stopwatch _openWatch = new Stopwatch();

        private float _scale = 1.0f;
        private float _animProgress = 1.0f;
        private bool _caretVisible = true;
        private bool _isOpen;
        private bool _closing;
        private int _openGeneration;

        private int _hoveredGridIdx = -1;
        private int _hoveredListIdx = -1;
        private bool _hoveredModePill;
        private int _listScroll;

        // Drag-and-drop state in Grid Expo mode
        private OverviewWindow _dragCandidateWin;
        private int _dragSourceWsIdx = -1;
        private Point _dragStartPt;
        private Point _dragCurrPt;
        private bool _isDragging;
        private int _dragHoverWsIdx = -1;

        // Computed layout geometry
        private Rectangle _headerRect;
        private Rectangle _modePillRect;
        private Rectangle _bodyRect;
        private Rectangle _listPanelRect;
        private Rectangle _listRect;
        private Rectangle _mapRect;
        private Rectangle _footerRect;

        private readonly List<Rectangle> _rowHeaderRects = new List<Rectangle>();
        private readonly Dictionary<int, Rectangle> _cardRects = new Dictionary<int, Rectangle>();
        private readonly Dictionary<int, Rectangle> _cardCanvasRects = new Dictionary<int, Rectangle>();

        public bool IsOpen { get { return _isOpen && Visible; } }

        public OverviewForm(
            string moduleDir,
            bool residentMode,
            EventWaitHandle standaloneCloseSignal = null)
        {
            _moduleDir = moduleDir ?? AppDomain.CurrentDomain.BaseDirectory;
            string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            _themePath = Path.Combine(_moduleDir, "theme.json");
            _cornersPath = Path.Combine(home, ".config", "colors", "corners.local.json");
            _glazeConfigPath = Path.Combine(home, ".glzr", "glazewm", "config.yaml");
            _residentMode = residentMode;
            _standaloneCloseSignal = standaloneCloseSignal;

            _theme = OverviewTheme.Default();
            _controller = new OverviewController(new OverviewSnapshot(new List<OverviewWorkspace>(), new List<OverviewWindow>(), string.Empty));

            ReloadConfigAssets(true);
            RebuildFonts(1.0f);

            _animTimer = new System.Windows.Forms.Timer { Interval = 15 };
            _animTimer.Tick += delegate
            {
                float t = Math.Min(1f, (float)(_animWatch.Elapsed.TotalMilliseconds / 135.0));
                _animProgress = 1f - (1f - t) * (1f - t) * (1f - t); // easeOutCubic
                UpdateLayout();
                Invalidate();
                if (t >= 1f)
                {
                    _animProgress = 1f;
                    UpdateLayout();
                    Invalidate();
                    _animTimer.Stop();
                }
            };

            _caretTimer = new System.Windows.Forms.Timer { Interval = 520 };
            _caretTimer.Tick += delegate
            {
                if (_isOpen && _controller.ViewMode == OverviewViewMode.List)
                {
                    _caretVisible = !_caretVisible;
                    Invalidate(_headerRect);
                }
            };

            _signalTimer = new System.Windows.Forms.Timer { Interval = 35 };
            _signalTimer.Tick += delegate
            {
                if (_standaloneCloseSignal != null && _standaloneCloseSignal.WaitOne(0))
                    DismissOverview();
            };

            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            TopMost = true;
            ShowInTaskbar = false;
            KeyPreview = true;
            DoubleBuffered = true;
            BackColor = _theme.Base;
            Text = "GlazeWM Workspace Overview";

            SetStyle(
                ControlStyles.AllPaintingInWmPaint |
                ControlStyles.UserPaint |
                ControlStyles.OptimizedDoubleBuffer |
                ControlStyles.ResizeRedraw,
                true);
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

        public void PrewarmAssets()
        {
            ReloadConfigAssets(false);
            try
            {
                _wallpaper = OverviewCapture.LoadOrRefreshWallpaper(_wallpaper, _theme);
                Screen primary = Screen.PrimaryScreen;
                if (primary != null)
                    EnsureBackdropCache(primary.Bounds.Size);
            }
            catch { }
        }

        public void ShowOverview(OverviewViewMode initialMode = OverviewViewMode.Grid)
        {
            if (_closing) return;

            ReloadConfigAssets(false);

            IntPtr fg = GetForegroundWindow();
            Screen target = (fg != IntPtr.Zero && fg != Handle)
                ? Screen.FromHandle(fg)
                : Screen.FromPoint(Cursor.Position);
            float newScale = ResolveScale(fg != IntPtr.Zero && fg != Handle ? fg : IntPtr.Zero);
            if (Math.Abs(newScale - _scale) > 0.01f)
            {
                _scale = newScale;
                RebuildFonts(_scale);
            }

            // Query GlazeWM fast and populate full topology (1-5 Mon1, 6-9 Mon2, S Scratchpad)
            string json = GlazeIpc.QueryMonitors(1200);
            List<WorkspaceTopologySlot> topo = (_topology != null && _topology.Count > 0)
                ? _topology
                : OverviewParser.BuildDefaultTopology(Screen.AllScreens.Length);
            OverviewSnapshot snap = OverviewParser.ParseMonitors(json, topo);
            _controller.ResetForOpen(snap, initialMode);

            // Immediately load any valid cached thumbnails on disk (invalidating empty WS) so frame 1 is populated
            Dictionary<string, Bitmap> diskThumbs = OverviewCapture.LoadCachedDiskThumbnails(snap);
            ReplaceThumbnails(diskThumbs, false);

            // Ensure wallpaper backdrop is ready (0ms when already warm in daemon)
            if (_wallpaper == null || _wallpaper.BaseArgb != _theme.Base.ToArgb() || _wallpaper.IsSolid != _theme.IsSolid)
            {
                try { _wallpaper = OverviewCapture.LoadOrRefreshWallpaper(_wallpaper, _theme); }
                catch { }
            }

            _hoveredGridIdx = -1;
            _hoveredListIdx = -1;
            _hoveredModePill = false;
            _listScroll = 0;
            _caretVisible = true;
            _openMousePos = Cursor.Position;
            CancelDrag();

            Bounds = target.Bounds;
            BackColor = _theme.Base;
            EnsureBackdropCache(ClientSize);
            UpdateLayout();

            int gen = Interlocked.Increment(ref _openGeneration);
            _isOpen = true;
            _animProgress = 0.01f;
            _animWatch.Restart();
            _openWatch.Restart();

            if (!Visible)
                Show();
            ForceForeground();

            _animTimer.Start();
            _caretTimer.Start();
            if (!_residentMode && _standaloneCloseSignal != null)
                _signalTimer.Start();

            Invalidate();

            // Async live high-res capture (PrintWindow over wallpaper for ALL populated workspaces incl. Scratchpad) + App Icons
            OverviewSnapshot capSnap = snap;
            Bitmap miniWpClone = CloneBitmapSafe(_wallpaper != null ? _wallpaper.Mini : null);
            Color fallbackBg = _theme.Surface;

            ThreadPool.QueueUserWorkItem(delegate
            {
                try
                {
                    // Refresh wallpaper in background if file changed on disk
                    Dictionary<string, Bitmap> live = OverviewCapture.CaptureLiveWorkspaces(capSnap, miniWpClone, fallbackBg, 960);

                    Dictionary<string, Bitmap> newIcons = new Dictionary<string, Bitmap>(StringComparer.OrdinalIgnoreCase);
                    for (int i = 0; i < capSnap.AllWindows.Count; i++)
                    {
                        OverviewWindow w = capSnap.AllWindows[i];
                        string key = IconKeyFor(w);
                        if (string.IsNullOrEmpty(key) || newIcons.ContainsKey(key)) continue;
                        bool alreadyCached;
                        lock (_appIcons) { alreadyCached = _appIcons.ContainsKey(key); }
                        if (alreadyCached) continue;

                        Bitmap ic = OverviewCapture.ExtractWindowIcon(w.Handle, w.ProcessName);
                        if (ic != null) newIcons[key] = ic;
                    }

                    if (gen != _openGeneration || !_isOpen || IsDisposed)
                    {
                        DisposeDict(live);
                        DisposeDict(newIcons);
                        return;
                    }

                    try
                    {
                        BeginInvoke((Action)delegate
                        {
                            if (gen != _openGeneration || !_isOpen || IsDisposed)
                            {
                                DisposeDict(live);
                                DisposeDict(newIcons);
                                return;
                            }
                            if (live != null && live.Count > 0)
                                ReplaceThumbnails(live, true);
                            if (newIcons.Count > 0)
                            {
                                lock (_appIcons)
                                {
                                    foreach (KeyValuePair<string, Bitmap> kv in newIcons)
                                    {
                                        Bitmap old;
                                        if (_appIcons.TryGetValue(kv.Key, out old) && old != null) old.Dispose();
                                        _appIcons[kv.Key] = kv.Value;
                                    }
                                }
                            }
                            Invalidate();
                        });
                    }
                    catch
                    {
                        DisposeDict(live);
                        DisposeDict(newIcons);
                    }
                }
                catch { }
                finally
                {
                    if (miniWpClone != null) miniWpClone.Dispose();
                }
            });
        }

        public void DismissOverview()
        {
            if (!_isOpen && _residentMode) return;
            _isOpen = false;
            Interlocked.Increment(ref _openGeneration);
            _animTimer.Stop();
            _caretTimer.Stop();
            _signalTimer.Stop();
            CancelDrag();

            if (_residentMode)
            {
                Hide();
                // Free transient workspace captures when hidden to keep daemon RAM lean
                ClearThumbnails();
            }
            else
            {
                if (_closing) return;
                _closing = true;
                Close();
            }
        }

        public void ShutdownResident()
        {
            _closing = true;
            _isOpen = false;
            _animTimer.Stop();
            _caretTimer.Stop();
            _signalTimer.Stop();
            Close();
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            if (!_residentMode)
            {
                ForceForeground();
                _animTimer.Start();
                _caretTimer.Start();
                if (_standaloneCloseSignal != null)
                    _signalTimer.Start();
            }
        }

        protected override void OnDeactivate(EventArgs e)
        {
            base.OnDeactivate(e);
            // Ignore transient activation handshakes in the first 220ms after opening
            if (_isOpen && !_closing && _openWatch.ElapsedMilliseconds > 220)
                DismissOverview();
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (_residentMode && !_closing && e.CloseReason == CloseReason.UserClosing)
            {
                e.Cancel = true;
                DismissOverview();
                return;
            }
            base.OnFormClosing(e);
        }

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            UpdateLayout();
        }

        protected override bool IsInputKey(Keys keyData)
        {
            Keys code = keyData & Keys.KeyCode;
            if (code == Keys.Tab || code == Keys.Escape || code == Keys.Enter ||
                code == Keys.Up || code == Keys.Down || code == Keys.Left || code == Keys.Right)
                return true;
            return base.IsInputKey(keyData);
        }

        protected override bool ProcessCmdKey(ref Message msg, Keys keyData)
        {
            string mapped = MapKey(keyData);
            if (mapped != null)
            {
                _caretVisible = true;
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
                _caretVisible = true;
                ApplyOutcome(_controller.HandleChar(e.KeyChar));
                e.Handled = true;
            }
        }

        protected override void OnMouseWheel(MouseEventArgs e)
        {
            base.OnMouseWheel(e);
            if (_controller.ViewMode == OverviewViewMode.List)
            {
                int step = e.Delta > 0 ? -S(56) : S(56);
                _listScroll = Math.Max(0, Math.Min(ComputeMaxListScroll(), _listScroll + step));
                Invalidate(_listRect);
            }
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            // Ignore synthetic WM_MOUSEMOVE on window show when stationary hidden cursor sits over a card
            Point curScreen = Cursor.Position;
            if (!_isDragging && _dragCandidateWin == null &&
                Math.Abs(curScreen.X - _openMousePos.X) <= 2 &&
                Math.Abs(curScreen.Y - _openMousePos.Y) <= 2)
                return;
            _openMousePos = new Point(int.MinValue, int.MinValue);

            bool overPill = _modePillRect.Contains(e.X, e.Y);
            bool changed = overPill != _hoveredModePill;
            _hoveredModePill = overPill;

            if (_dragCandidateWin != null)
            {
                _dragCurrPt = e.Location;
                int dx = e.X - _dragStartPt.X;
                int dy = e.Y - _dragStartPt.Y;
                if (!_isDragging && (dx * dx + dy * dy) >= S(8) * S(8))
                    _isDragging = true;

                if (_isDragging)
                {
                    int targetWs = HitTestCard(e.X, e.Y);
                    _dragHoverWsIdx = (targetWs >= 0 && targetWs != _dragSourceWsIdx) ? targetWs : -1;
                    Cursor = _dragHoverWsIdx >= 0 ? Cursors.Hand : Cursors.SizeAll;
                    Invalidate();
                    return;
                }
            }

            if (_controller.ViewMode == OverviewViewMode.Grid)
            {
                int idx = overPill ? -1 : HitTestCard(e.X, e.Y);
                if (idx != _hoveredGridIdx) { _hoveredGridIdx = idx; changed = true; }
                Cursor = (overPill || idx >= 0) ? Cursors.Hand : Cursors.Default;
            }
            else
            {
                int idx = overPill ? -1 : HitTestListRow(e.X, e.Y);
                if (idx != _hoveredListIdx) { _hoveredListIdx = idx; changed = true; }
                Cursor = (overPill || idx >= 0) ? Cursors.Hand : Cursors.Default;
            }

            if (changed) Invalidate();
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            base.OnMouseDown(e);
            if (e.Button == MouseButtons.Right) { DismissOverview(); return; }
            if (e.Button != MouseButtons.Left) return;

            if (_modePillRect.Contains(e.X, e.Y))
            {
                ApplyOutcome(_controller.ToggleViewMode());
                return;
            }

            if (_controller.ViewMode == OverviewViewMode.Grid)
            {
                int wsIdx = HitTestCard(e.X, e.Y);
                if (wsIdx >= 0)
                {
                    OverviewWindow hitWin = HitTestWindowInCard(wsIdx, e.X, e.Y);
                    if (hitWin != null)
                    {
                        _dragCandidateWin = hitWin;
                        _dragSourceWsIdx = wsIdx;
                        _dragStartPt = e.Location;
                        _dragCurrPt = e.Location;
                        _isDragging = false;
                        _dragHoverWsIdx = -1;
                        return;
                    }

                    _controller.SelectWorkspaceIndex(wsIdx);
                    ApplyOutcome(_controller.ActivateWorkspace(_controller.SelectedWorkspace));
                }
                else if (!_headerRect.Contains(e.X, e.Y) && !_footerRect.Contains(e.X, e.Y))
                {
                    // Clicking empty backdrop outside cards dismisses overview (like hyprexpo)
                    DismissOverview();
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
                else if (!_listPanelRect.Contains(e.X, e.Y) && !_headerRect.Contains(e.X, e.Y) && !_footerRect.Contains(e.X, e.Y))
                {
                    DismissOverview();
                }
            }
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            base.OnMouseUp(e);
            if (e.Button != MouseButtons.Left) return;

            if (_dragCandidateWin != null)
            {
                OverviewWindow win = _dragCandidateWin;
                int srcIdx = _dragSourceWsIdx;
                bool wasDragging = _isDragging;
                int dropIdx = _dragHoverWsIdx;
                CancelDrag();

                if (wasDragging && dropIdx >= 0 && dropIdx < _controller.Workspaces.Count)
                {
                    OverviewWorkspace targetWs = _controller.Workspaces[dropIdx];
                    ApplyOutcome(new OverviewOutcome(OverviewOutcomeKind.MoveWindowToWorkspace, targetWs, win, targetWs.Name));
                }
                else if (!wasDragging && srcIdx >= 0 && srcIdx < _controller.Workspaces.Count)
                {
                    _controller.SelectWorkspaceIndex(srcIdx);
                    ApplyOutcome(_controller.ActivateWorkspace(_controller.SelectedWorkspace));
                }
                else
                {
                    Invalidate();
                }
            }
        }

        private void CancelDrag()
        {
            _dragCandidateWin = null;
            _dragSourceWsIdx = -1;
            _isDragging = false;
            _dragHoverWsIdx = -1;
        }

        private void ApplyOutcome(OverviewOutcome outcome)
        {
            if (outcome == null || outcome.Kind == OverviewOutcomeKind.None) return;

            if (outcome.Kind == OverviewOutcomeKind.Close)
            {
                DismissOverview();
                return;
            }
            if (outcome.Kind == OverviewOutcomeKind.Updated)
            {
                UpdateLayout();
                EnsureListRowVisible(_controller.SelectedWindowIndex);
                Invalidate();
                return;
            }
            if (outcome.Kind == OverviewOutcomeKind.ToggleScratchpad)
            {
                DismissOverview();
                GlazeIpc.ToggleScratchpad();
                return;
            }
            if (outcome.Kind == OverviewOutcomeKind.FocusWorkspace)
            {
                string wsName = outcome.TargetWorkspaceName;
                string curWs = _controller.Snapshot.FocusedWorkspaceName;
                DismissOverview();
                if (!string.IsNullOrEmpty(wsName) && !string.Equals(wsName, curWs, StringComparison.OrdinalIgnoreCase))
                    GlazeIpc.SwitchWorkspaceAnimated(wsName);
                return;
            }
            if (outcome.Kind == OverviewOutcomeKind.FocusWindow && outcome.Window != null)
            {
                OverviewWindow win = outcome.Window;
                OverviewSnapshot snap = _controller.Snapshot;
                DismissOverview();
                GlazeIpc.FocusWindowClean(win, snap);
                return;
            }
            if (outcome.Kind == OverviewOutcomeKind.SummonWindow && outcome.Window != null)
            {
                string curWs = _controller.Snapshot.FocusedWorkspaceName;
                if (!string.IsNullOrEmpty(curWs))
                {
                    OverviewWindow win = outcome.Window;
                    DismissOverview();
                    GlazeIpc.MoveWindowToWorkspace(win.Id, curWs);
                    GlazeIpc.SendCommand("command focus --container-id " + win.Id);
                }
                return;
            }
            if (outcome.Kind == OverviewOutcomeKind.MoveWindowToWorkspace && outcome.Window != null && !string.IsNullOrEmpty(outcome.TargetWorkspaceName))
            {
                GlazeIpc.MoveWindowToWorkspace(outcome.Window.Id, outcome.TargetWorkspaceName);
                RefreshSnapshotAsync(60);
                return;
            }
            if (outcome.Kind == OverviewOutcomeKind.StashWindow && outcome.Window != null)
            {
                GlazeIpc.MoveWindowToWorkspace(outcome.Window.Id, "S");
                RefreshSnapshotAsync(60);
                return;
            }
            if (outcome.Kind == OverviewOutcomeKind.CloseWindow && outcome.Window != null)
            {
                string closedId = outcome.Window.Id;
                GlazeIpc.SendCommand("command --id " + closedId + " close");
                RefreshAfterCloseAsync(closedId);
            }
        }

        private void RefreshSnapshotAsync(int delayMs)
        {
            int gen = _openGeneration;
            ThreadPool.QueueUserWorkItem(delegate
            {
                if (delayMs > 0) Thread.Sleep(delayMs);
                string json = GlazeIpc.QueryMonitors(1000);
                if (string.IsNullOrEmpty(json) || gen != _openGeneration || !_isOpen || IsDisposed) return;

                List<WorkspaceTopologySlot> topo = (_topology != null && _topology.Count > 0)
                    ? _topology
                    : OverviewParser.BuildDefaultTopology(Screen.AllScreens.Length);
                OverviewSnapshot snap = OverviewParser.ParseMonitors(json, topo);
                Bitmap miniClone = CloneBitmapSafe(_wallpaper != null ? _wallpaper.Mini : null);
                Dictionary<string, Bitmap> live = null;
                try { live = OverviewCapture.CaptureLiveWorkspaces(snap, miniClone, _theme.Surface, 960); }
                finally { if (miniClone != null) miniClone.Dispose(); }

                if (gen != _openGeneration || !_isOpen || IsDisposed) { DisposeDict(live); return; }
                try
                {
                    BeginInvoke((Action)delegate
                    {
                        if (gen != _openGeneration || !_isOpen || IsDisposed) { DisposeDict(live); return; }
                        _controller.LoadSnapshot(snap);
                        ReplaceThumbnails(live, false);
                        UpdateLayout();
                        EnsureListRowVisible(_controller.SelectedWindowIndex);
                        Invalidate();
                    });
                }
                catch { DisposeDict(live); }
            });
        }

        private void RefreshAfterCloseAsync(string closedId)
        {
            int gen = _openGeneration;
            ThreadPool.QueueUserWorkItem(delegate
            {
                // Poll briefly (up to 450ms) until GlazeWM removes the closed window
                string lastJson = null;
                for (int attempt = 0; attempt < 6; attempt++)
                {
                    Thread.Sleep(75);
                    if (gen != _openGeneration || !_isOpen || IsDisposed) return;
                    lastJson = GlazeIpc.QueryMonitors(800);
                    if (!string.IsNullOrEmpty(lastJson) && lastJson.IndexOf(closedId, StringComparison.OrdinalIgnoreCase) < 0)
                        break;
                }
                if (string.IsNullOrEmpty(lastJson)) return;
                List<WorkspaceTopologySlot> topo = (_topology != null && _topology.Count > 0)
                    ? _topology
                    : OverviewParser.BuildDefaultTopology(Screen.AllScreens.Length);
                OverviewSnapshot snap = OverviewParser.ParseMonitors(lastJson, topo);

                try
                {
                    BeginInvoke((Action)delegate
                    {
                        if (gen != _openGeneration || !_isOpen || IsDisposed) return;
                        _controller.LoadSnapshot(snap);
                        UpdateLayout();
                        EnsureListRowVisible(_controller.SelectedWindowIndex);
                        Invalidate();
                    });
                }
                catch { }
            });
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;

            DrawBackdrop(g);
            DrawHeader(g);
            if (_controller.ViewMode == OverviewViewMode.Grid)
                DrawGridBody(g);
            else
                DrawListBody(g);
            DrawFooter(g);

            if (_isDragging && _dragCandidateWin != null)
                DrawDragGhost(g);
        }

        private void EnsureBackdropCache(Size size)
        {
            if (size.Width < 16 || size.Height < 16) return;
            int themeArgb = _theme.Base.ToArgb();
            if (_cachedBackdrop != null &&
                _cachedBackdropSize == size &&
                _cachedBackdropThemeArgb == themeArgb &&
                _cachedBackdropIsSolid == _theme.IsSolid)
            {
                return;
            }

            if (_cachedBackdrop != null) { _cachedBackdrop.Dispose(); _cachedBackdrop = null; }
            Bitmap bmp = new Bitmap(size.Width, size.Height, System.Drawing.Imaging.PixelFormat.Format24bppRgb);
            using (Graphics g = Graphics.FromImage(bmp))
            {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                g.InterpolationMode = InterpolationMode.HighQualityBilinear;
                Rectangle rect = new Rectangle(0, 0, size.Width, size.Height);
                if (!_theme.IsSolid && _wallpaper != null && _wallpaper.Backdrop != null)
                {
                    OverviewCapture.DrawImageCover(g, _wallpaper.Backdrop, rect);
                }
                else
                {
                    Color c1 = _theme.Base;
                    Color c2 = OverviewTheme.Blend(_theme.Base, _theme.Surface, 0.45f);
                    using (LinearGradientBrush bg = new LinearGradientBrush(rect, c1, c2, 135f))
                        g.FillRectangle(bg, rect);
                }

                using (GraphicsPath vp = new GraphicsPath())
                {
                    RectangleF vr = new RectangleF(-size.Width * 0.15f, -size.Height * 0.15f, size.Width * 1.3f, size.Height * 1.3f);
                    vp.AddEllipse(vr);
                    using (PathGradientBrush pgb = new PathGradientBrush(vp))
                    {
                        pgb.CenterColor = Color.FromArgb(0, _theme.Base);
                        pgb.SurroundColors = new[] { Color.FromArgb(_theme.IsLight ? 55 : 115, _theme.Base) };
                        g.FillRectangle(pgb, rect);
                    }
                }
            }
            _cachedBackdrop = bmp;
            _cachedBackdropSize = size;
            _cachedBackdropThemeArgb = themeArgb;
            _cachedBackdropIsSolid = _theme.IsSolid;
        }

        private void DrawBackdrop(Graphics g)
        {
            EnsureBackdropCache(ClientSize);
            if (_cachedBackdrop != null)
                g.DrawImageUnscaled(_cachedBackdrop, 0, 0);
            else
                g.Clear(_theme.Base);
        }

        private void DrawHeader(Graphics g)
        {
            float r = _squareCorners ? 0f : S(12);
            using (GraphicsPath hp = CreateRoundedRect(_headerRect, r))
            using (SolidBrush sb = new SolidBrush(Color.FromArgb(_theme.IsSolid ? 255 : 230, _theme.Surface)))
            using (Pen bp = new Pen(Color.FromArgb(135, _theme.Overlay), 1.2f))
            {
                g.FillPath(sb, hp);
                g.DrawPath(bp, hp);
            }

            if (_controller.ViewMode == OverviewViewMode.Grid)
            {
                int lx = _headerRect.Left + S(18);
                int cy = _headerRect.Top + _headerRect.Height / 2;

                // Hyprland diamond glyph
                using (SolidBrush ab = new SolidBrush(_theme.Rose))
                    DrawCrispText(g, "\u2726", _fontTitle, new Rectangle(lx, _headerRect.Top, S(24), _headerRect.Height), _theme.Rose, TextFormatFlags.VerticalCenter);

                lx += S(24);
                string title = "Workspace Overview";
                Size titleSz = MeasureCrispText(g, title, _fontTitle);
                DrawCrispText(g, title, _fontTitle, new Rectangle(lx, _headerRect.Top, titleSz.Width + S(8), _headerRect.Height), _theme.Text, TextFormatFlags.VerticalCenter);

                lx += titleSz.Width + S(16);
                int populatedCount = 0;
                for (int i = 0; i < _controller.Workspaces.Count; i++)
                    if (!_controller.Workspaces[i].IsEmpty) populatedCount++;

                string stat1 = string.Format("{0} ativos", populatedCount);
                lx = DrawStatChip(g, lx, cy, stat1, _theme.Pine);
                lx += S(8);
                string stat2 = string.Format("{0} {1}", _controller.Snapshot.AllWindows.Count, _controller.Snapshot.AllWindows.Count == 1 ? "janela" : "janelas");
                DrawStatChip(g, lx, cy, stat2, _theme.Foam);
            }
            else
            {
                // Fuzzy search bar with icon, blinking caret, and match counter
                int lx = _headerRect.Left + S(18);
                DrawCrispText(g, "\u2315", _fontTitle, new Rectangle(lx, _headerRect.Top, S(26), _headerRect.Height), _theme.Rose, TextFormatFlags.VerticalCenter);
                lx += S(26);

                string countText = string.Format("{0} / {1}", _controller.FilteredWindows.Count, _controller.Snapshot.AllWindows.Count);
                Size countSz = MeasureCrispText(g, countText, _fontBadge);
                int countW = countSz.Width + S(18);
                Rectangle countRect = new Rectangle(_modePillRect.Left - countW - S(12), _headerRect.Top + (_headerRect.Height - S(24)) / 2, countW, S(24));
                using (GraphicsPath cp = CreateRoundedRect(countRect, _squareCorners ? 0f : S(6)))
                using (SolidBrush cb = new SolidBrush(_theme.Overlay))
                    g.FillPath(cb, cp);
                DrawCrispText(g, countText, _fontBadge, countRect, _theme.Subtle, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);

                int textAvail = Math.Max(S(80), countRect.Left - lx - S(12));
                bool hasQ = !string.IsNullOrEmpty(_controller.Query);
                if (hasQ)
                {
                    DrawCrispText(g, _controller.Query, _fontSearch, new Rectangle(lx, _headerRect.Top, textAvail, _headerRect.Height), _theme.Text, TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);
                    if (_caretVisible)
                    {
                        Size qSz = MeasureCrispText(g, _controller.Query, _fontSearch);
                        int caretX = Math.Min(lx + qSz.Width + S(2), lx + textAvail - S(2));
                        using (Pen cp = new Pen(_theme.Rose, Math.Max(1.8f, 2f * _scale)))
                            g.DrawLine(cp, caretX, _headerRect.Top + S(12), caretX, _headerRect.Bottom - S(12));
                    }
                }
                else
                {
                    if (_caretVisible)
                    {
                        using (Pen cp = new Pen(_theme.Rose, Math.Max(1.8f, 2f * _scale)))
                            g.DrawLine(cp, lx, _headerRect.Top + S(12), lx, _headerRect.Bottom - S(12));
                    }
                    DrawCrispText(g, "Buscar janela, processo ou workspace (fuzzy)...", _fontSearchItalic, new Rectangle(lx + S(6), _headerRect.Top, textAvail - S(6), _headerRect.Height), _theme.Muted, TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);
                }
            }

            // Mode toggle pill with keycap
            Color pillBg = _hoveredModePill ? OverviewTheme.Blend(_theme.Overlay, _theme.Rose, 0.22f) : _theme.Overlay;
            Color pillBd = _hoveredModePill ? _theme.Rose : Color.FromArgb(120, _theme.Muted);
            using (GraphicsPath pp = CreateRoundedRect(_modePillRect, _squareCorners ? 0f : S(8)))
            using (SolidBrush pb = new SolidBrush(pillBg))
            using (Pen ppen = new Pen(pillBd, 1.2f))
            {
                g.FillPath(pb, pp);
                g.DrawPath(ppen, pp);
            }

            string modeLabel = _controller.ViewMode == OverviewViewMode.Grid ? "Lista Fuzzy" : "Grid Expo";
            Rectangle keycapRect = new Rectangle(_modePillRect.Right - S(42), _modePillRect.Top + S(5), S(34), _modePillRect.Height - S(10));
            Rectangle labelRect = new Rectangle(_modePillRect.Left + S(10), _modePillRect.Top, keycapRect.Left - _modePillRect.Left - S(14), _modePillRect.Height);
            DrawCrispText(g, modeLabel, _fontBadge, labelRect, _theme.Text, TextFormatFlags.VerticalCenter);

            using (GraphicsPath kp = CreateRoundedRect(keycapRect, _squareCorners ? 0f : S(5)))
            using (SolidBrush kb = new SolidBrush(_theme.Base))
            using (Pen kpen = new Pen(Color.FromArgb(110, _theme.Muted), 1f))
            {
                g.FillPath(kb, kp);
                g.DrawPath(kpen, kp);
            }
            DrawCrispText(g, "Tab", _fontKeycap, keycapRect, _theme.Rose, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
        }

        private int DrawStatChip(Graphics g, int x, int centerY, string text, Color accent)
        {
            Size sz = MeasureCrispText(g, text, _fontCardMeta);
            int w = sz.Width + S(16);
            int h = S(22);
            Rectangle r = new Rectangle(x, centerY - h / 2, w, h);
            using (GraphicsPath gp = CreateRoundedRect(r, _squareCorners ? 0f : S(6)))
            using (SolidBrush sb = new SolidBrush(Color.FromArgb(36, accent)))
            using (Pen pen = new Pen(Color.FromArgb(95, accent), 1f))
            {
                g.FillPath(sb, gp);
                g.DrawPath(pen, gp);
            }
            DrawCrispText(g, text, _fontCardMeta, r, accent, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
            return r.Right;
        }

        private void DrawGridBody(Graphics g)
        {
            IList<OverviewGridRow> rows = _controller.GridRows;
            if (rows.Count == 0)
            {
                DrawCrispText(g, "Nenhum workspace encontrado", _fontTitle, _bodyRect, _theme.Muted, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
                return;
            }

            // Draw monitor section headers
            for (int r = 0; r < rows.Count && r < _rowHeaderRects.Count; r++)
            {
                OverviewGridRow row = rows[r];
                Rectangle hr = _rowHeaderRects[r];
                if (hr.Height <= 0 || string.IsNullOrEmpty(row.Label)) continue;

                string full = string.IsNullOrEmpty(row.Subtitle)
                    ? row.Label.ToUpperInvariant()
                    : (row.Label.ToUpperInvariant() + "   \u00b7   " + row.Subtitle);
                Size sz = MeasureCrispText(g, full, _fontSection);
                DrawCrispText(g, full, _fontSection, new Rectangle(hr.Left, hr.Top, sz.Width + S(8), hr.Height), _theme.Subtle, TextFormatFlags.VerticalCenter);

                int lineX = hr.Left + sz.Width + S(16);
                if (lineX < hr.Right - S(20))
                {
                    int ly = hr.Top + hr.Height / 2;
                    using (Pen lp = new Pen(Color.FromArgb(75, _theme.Muted), 1f))
                        g.DrawLine(lp, lineX, ly, hr.Right, ly);
                }
            }

            // Draw every workspace card
            IList<OverviewWorkspace> list = _controller.Workspaces;
            for (int i = 0; i < list.Count; i++)
            {
                Rectangle card;
                Rectangle canvas;
                if (!_cardRects.TryGetValue(i, out card) || !_cardCanvasRects.TryGetValue(i, out canvas))
                    continue;

                OverviewWorkspace ws = list[i];
                bool selected = i == _controller.SelectedWorkspaceIndex;
                bool hovered = i == _hoveredGridIdx;
                bool dropTarget = _isDragging && i == _dragHoverWsIdx;

                DrawWorkspaceCard(g, ws, card, canvas, selected, hovered, dropTarget);
            }
        }

        private void DrawWorkspaceCard(
            Graphics g,
            OverviewWorkspace ws,
            Rectangle card,
            Rectangle canvas,
            bool selected,
            bool hovered,
            bool dropTarget)
        {
            float cardRadius = _squareCorners ? 0f : S(12);

            // Soft outer glow halo on selected or drag drop target
            if (selected || dropTarget)
            {
                Color haloCol = dropTarget ? _theme.Foam : _theme.Rose;
                RectangleF haloRect = new RectangleF(card.X - S(3), card.Y - S(3), card.Width + S(6), card.Height + S(6));
                using (GraphicsPath hp = CreateRoundedRect(haloRect, _squareCorners ? 0f : S(15)))
                using (Pen hpen = new Pen(Color.FromArgb(70, haloCol), Math.Max(4f, 4.5f * _scale)))
                    g.DrawPath(hpen, hp);
            }

            Color cardBg = selected
                ? Color.FromArgb(_theme.IsSolid ? 255 : 238, _theme.Overlay)
                : (hovered ? Color.FromArgb(_theme.IsSolid ? 255 : 232, OverviewTheme.Blend(_theme.Surface, _theme.Overlay, 0.55f))
                           : Color.FromArgb(_theme.IsSolid ? 255 : 218, _theme.Surface));

            using (GraphicsPath cp = CreateRoundedRect(card, cardRadius))
            using (SolidBrush cb = new SolidBrush(cardBg))
            {
                g.FillPath(cb, cp);
                if (dropTarget)
                {
                    using (Pen dp = new Pen(_theme.Foam, Math.Max(2.2f, 2.5f * _scale)))
                    {
                        dp.DashStyle = DashStyle.Dash;
                        g.DrawPath(dp, cp);
                    }
                }
                else if (selected)
                {
                    using (LinearGradientBrush grad = new LinearGradientBrush(card, _theme.Rose, _theme.Iris, 45f))
                    using (Pen sp = new Pen(grad, Math.Max(2.0f, 2.4f * _scale)))
                        g.DrawPath(sp, cp);
                }
                else if (ws.IsScratchpad)
                {
                    using (Pen bp = new Pen(Color.FromArgb(hovered ? 190 : 120, _theme.Iris), 1.2f))
                        g.DrawPath(bp, cp);
                }
                else
                {
                    using (Pen bp = new Pen(Color.FromArgb(hovered ? 175 : 95, hovered ? _theme.Rose : _theme.Muted), 1.1f))
                        g.DrawPath(bp, cp);
                }
            }

            // Card header strip
            int pad = S(10);
            int hdrH = Math.Max(S(26), canvas.Top - card.Top - S(6));
            Rectangle hdr = new Rectangle(card.Left + pad, card.Top + S(4), card.Width - pad * 2, hdrH);

            // Workspace keycap badge
            int badgeW = S(24);
            int badgeH = S(20);
            Rectangle badge = new Rectangle(hdr.Left, hdr.Top + (hdr.Height - badgeH) / 2, badgeW, badgeH);
            Color badgeBg = selected ? _theme.Rose : (ws.HasFocus ? _theme.Pine : (ws.IsScratchpad ? Color.FromArgb(55, _theme.Iris) : _theme.Base));
            Color badgeFg = (selected || ws.HasFocus) ? _theme.Base : (ws.IsScratchpad ? _theme.Iris : _theme.Text);
            using (GraphicsPath bp = CreateRoundedRect(badge, _squareCorners ? 0f : S(6)))
            using (SolidBrush bb = new SolidBrush(badgeBg))
                g.FillPath(bb, bp);
            DrawCrispText(g, ws.DisplayName, _fontBadge, badge, badgeFg, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);

            // Right status badge (ativo / visível / vazio / drop hint)
            int rightReserve = 0;
            if (dropTarget)
            {
                rightReserve = DrawCardStatusPill(g, hdr, "+ mover", _theme.Foam);
            }
            else if (ws.HasFocus)
            {
                rightReserve = DrawCardStatusPill(g, hdr, "\u25cf ativo", _theme.Pine);
            }
            else if (ws.IsDisplayed)
            {
                rightReserve = DrawCardStatusPill(g, hdr, "\u25cf vis\u00edvel", _theme.Foam);
            }
            else if (ws.IsScratchpad)
            {
                rightReserve = DrawCardStatusPill(g, hdr, "Alt+~", _theme.Iris);
            }

            // Clean title with crisp spacing (fixes "1janela" kerning!)
            int titleX = badge.Right + S(8);
            int titleW = Math.Max(S(20), hdr.Right - rightReserve - titleX - S(4));
            string cardLabel = ws.IsScratchpad
                ? (ws.IsEmpty ? "Scratchpad" : string.Format("Scratchpad \u00b7 {0}", ws.Windows.Count))
                : (ws.IsEmpty ? "Vazio" : string.Format("{0} {1}", ws.Windows.Count, ws.Windows.Count == 1 ? "janela" : "janelas"));
            Color labelCol = ws.IsEmpty ? _theme.Muted : (selected ? _theme.Text : _theme.Subtle);
            DrawCrispText(g, cardLabel, _fontCardTitle, new Rectangle(titleX, hdr.Top, titleW, hdr.Height), labelCol, TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);

            // Aspect-locked workspace preview canvas
            DrawWorkspaceCanvas(g, canvas, ws, null, true);

            // Compact app icon + process footer strip below canvas when space allows
            int stripTop = canvas.Bottom + S(4);
            int stripH = card.Bottom - stripTop - S(4);
            if (stripH >= S(18) && !ws.IsEmpty)
            {
                DrawCardAppStrip(g, new Rectangle(card.Left + pad, stripTop, card.Width - pad * 2, stripH), ws);
            }
        }

        private int DrawCardStatusPill(Graphics g, Rectangle hdr, string label, Color accent)
        {
            Size sz = MeasureCrispText(g, label, _fontCardMeta);
            int w = sz.Width + S(12);
            int h = S(18);
            Rectangle pill = new Rectangle(hdr.Right - w, hdr.Top + (hdr.Height - h) / 2, w, h);
            using (GraphicsPath bp = CreateRoundedRect(pill, _squareCorners ? 0f : S(5)))
            using (SolidBrush bb = new SolidBrush(Color.FromArgb(40, accent)))
                g.FillPath(bb, bp);
            DrawCrispText(g, label, _fontCardMeta, pill, accent, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
            return w + S(6);
        }

        private void DrawCardAppStrip(Graphics g, Rectangle strip, OverviewWorkspace ws)
        {
            int x = strip.Left;
            int iconSize = S(14);
            int maxShow = Math.Min(3, ws.Windows.Count);
            for (int i = 0; i < maxShow; i++)
            {
                OverviewWindow w = ws.Windows[i];
                Bitmap ic = GetCachedIcon(w);
                if (ic != null)
                {
                    g.DrawImage(ic, new Rectangle(x, strip.Top + (strip.Height - iconSize) / 2, iconSize, iconSize));
                    x += iconSize + S(4);
                }

                string label = ShortAppLabel(w);
                Size sz = MeasureCrispText(g, label, _fontCardMeta);
                int avail = strip.Right - x;
                if (avail < S(24)) break;
                int drawW = Math.Min(avail, Math.Min(S(115), sz.Width + S(4)));
                DrawCrispText(g, label, _fontCardMeta, new Rectangle(x, strip.Top, drawW, strip.Height), w.HasFocus ? _theme.Text : _theme.Muted, TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);
                x += drawW + S(8);
                if (x >= strip.Right - S(24)) break;
            }

            if (ws.Windows.Count > maxShow && x < strip.Right - S(16))
            {
                string more = "+" + (ws.Windows.Count - maxShow);
                DrawCrispText(g, more, _fontCardMeta, new Rectangle(x, strip.Top, strip.Right - x, strip.Height), _theme.Muted, TextFormatFlags.VerticalCenter);
            }
        }

        private void DrawWorkspaceCanvas(Graphics g, Rectangle canvas, OverviewWorkspace ws, string highlightWindowId, bool cleanScreenshotMode)
        {
            float cr = _squareCorners ? 0f : S(8);
            using (GraphicsPath cp = CreateRoundedRect(canvas, cr))
            {
                GraphicsState st = g.Save();
                g.SetClip(cp);

                Bitmap thumb = null;
                bool hasThumb = !ws.IsEmpty && _wsThumbs.TryGetValue(ws.Name, out thumb) && thumb != null;

                if (hasThumb)
                {
                    // Exact aspect-ratio-preserved high-res screenshot (ZERO squishing, ZERO muddy rose wash!)
                    OverviewCapture.DrawImageCover(g, thumb, canvas);
                }
                else if (_wallpaper != null && _wallpaper.Mini != null)
                {
                    OverviewCapture.DrawImageCover(g, _wallpaper.Mini, canvas);
                    int dimAlpha = ws.IsEmpty ? (_theme.IsLight ? 125 : 155) : (_theme.IsLight ? 70 : 95);
                    using (SolidBrush scrim = new SolidBrush(Color.FromArgb(dimAlpha, _theme.Base)))
                        g.FillRectangle(scrim, canvas);
                }
                else
                {
                    using (LinearGradientBrush grad = new LinearGradientBrush(canvas, _theme.Base, _theme.Surface, 135f))
                        g.FillRectangle(grad, canvas);
                }

                if (ws.IsEmpty)
                {
                    // Subtle hyprexpo empty workspace indicator (true GDI+ alpha over wallpaper)
                    using (SolidBrush eb = new SolidBrush(Color.FromArgb(95, _theme.Subtle)))
                    using (StringFormat esf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                        g.DrawString(ws.DisplayName, _fontEmptyNum, eb, canvas, esf);
                }
                else
                {
                    for (int i = 0; i < ws.Windows.Count; i++)
                    {
                        OverviewWindow w = ws.Windows[i];
                        if (w.Width <= 0 || w.Height <= 0) continue;

                        RectangleF wr = ComputeWindowPreviewRect(canvas, ws, w);
                        bool isSelectedHl = !string.IsNullOrEmpty(highlightWindowId) && string.Equals(w.Id, highlightWindowId, StringComparison.Ordinal);
                        bool isFocused = string.IsNullOrEmpty(highlightWindowId) ? w.HasFocus : isSelectedHl;

                        using (GraphicsPath wp = CreateRoundedRect(wr, _squareCorners ? 0f : S(4)))
                        {
                            if (hasThumb)
                            {
                                if (!string.IsNullOrEmpty(highlightWindowId))
                                {
                                    // In Fuzzy List preview: dim non-selected siblings slightly so the selected window pops crystal clear!
                                    if (!isSelectedHl)
                                    {
                                        using (SolidBrush dimB = new SolidBrush(Color.FromArgb(95, _theme.Base)))
                                            g.FillPath(dimB, wp);
                                    }
                                    else
                                    {
                                        using (Pen hlPen = new Pen(_theme.Rose, Math.Max(2.0f, 2.2f * _scale)))
                                            g.DrawPath(hlPen, wp);
                                    }
                                }
                                else if (cleanScreenshotMode && isFocused)
                                {
                                    // In Grid Expo: crisp subtle focus border ONLY (never wash out the real screenshot!)
                                    using (Pen focusPen = new Pen(Color.FromArgb(200, _theme.Rose), Math.Max(1.4f, 1.5f * _scale)))
                                        g.DrawPath(focusPen, wp);
                                }
                            }
                            else
                            {
                                // Clean wireframe fallback (while live capture loads or for uncapturable windows)
                                Color fillCol = isFocused
                                    ? Color.FromArgb(215, _theme.Overlay)
                                    : Color.FromArgb(185, _theme.Surface);
                                using (SolidBrush wb = new SolidBrush(fillCol))
                                    g.FillPath(wb, wp);
                                using (Pen wpen = new Pen(isFocused ? _theme.Rose : Color.FromArgb(145, _theme.Muted), isFocused ? 1.8f : 1f))
                                    g.DrawPath(wpen, wp);

                                if (wr.Width >= S(56) && wr.Height >= S(26))
                                {
                                    Rectangle txtR = new Rectangle((int)wr.X + S(6), (int)wr.Y + S(6), (int)wr.Width - S(12), S(18));
                                    DrawCrispText(g, ShortAppLabel(w), _fontCardMeta, txtR, isFocused ? _theme.Rose : _theme.Text, TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);
                                    if (wr.Height >= S(46) && !string.IsNullOrEmpty(w.Title))
                                    {
                                        Rectangle subR = new Rectangle((int)wr.X + S(6), (int)wr.Y + S(24), (int)wr.Width - S(12), S(16));
                                        DrawCrispText(g, w.Title, _fontMeta, subR, _theme.Muted, TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);
                                    }
                                }
                            }
                        }
                    }
                }

                g.Restore(st);
                using (Pen cb = new Pen(Color.FromArgb(115, _theme.Overlay), 1f))
                    g.DrawPath(cb, cp);
            }
        }

        private void DrawListBody(Graphics g)
        {
            float pr = _squareCorners ? 0f : S(14);
            using (GraphicsPath pp = CreateRoundedRect(_listPanelRect, pr))
            using (SolidBrush sb = new SolidBrush(Color.FromArgb(_theme.IsSolid ? 255 : 235, _theme.Surface)))
            using (Pen bp = new Pen(Color.FromArgb(140, _theme.Overlay), 1.3f))
            {
                g.FillPath(sb, pp);
                g.DrawPath(bp, pp);
            }

            using (Pen div = new Pen(Color.FromArgb(125, _theme.Overlay), 1f))
                g.DrawLine(div, _listRect.Right, _listPanelRect.Top + S(12), _listRect.Right, _listPanelRect.Bottom - S(12));

            GraphicsState clip = g.Save();
            g.SetClip(_listRect);
            try
            {
                IList<FilteredWindowEntry> entries = _controller.FilteredEntries;
                if (entries.Count == 0)
                {
                    DrawCrispText(g, "Nenhuma janela corresponde \u00e0 busca", _fontSearch, _listRect, _theme.Muted, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
                }
                else
                {
                    int rowH = S(58);
                    int gap = S(6);
                    int pad = S(12);
                    for (int i = 0; i < entries.Count; i++)
                    {
                        int y = _listRect.Top + pad + i * (rowH + gap) - _listScroll;
                        if (y + rowH < _listRect.Top || y > _listRect.Bottom) continue;
                        Rectangle row = new Rectangle(_listRect.Left + pad, y, _listRect.Width - pad * 2, rowH);
                        DrawWindowRow(g, entries[i], row, i == _controller.SelectedWindowIndex, i == _hoveredListIdx);
                    }
                }
            }
            finally
            {
                g.Restore(clip);
            }

            // Right preview pane: exact monitor aspect-ratio live preview + rich metadata
            OverviewWindow sel = _controller.SelectedWindow;
            if (sel == null) return;
            OverviewWorkspace ws = _controller.Snapshot.FindWorkspace(sel.WorkspaceName);
            int mPad = S(18);
            int availW = _mapRect.Width - mPad * 2;
            int availH = Math.Max(S(150), _mapRect.Height - S(165));

            int monW = ws != null ? ws.MonitorWidth : 1920;
            int monH = ws != null ? ws.MonitorHeight : 1080;
            Rectangle canvas = FitAspectRect(new Rectangle(_mapRect.Left + mPad, _mapRect.Top + mPad, availW, availH), monW, monH);
            if (ws != null)
                DrawWorkspaceCanvas(g, canvas, ws, sel.Id, false);

            int metaY = canvas.Bottom + S(16);
            int metaX = _mapRect.Left + mPad;
            int metaW = availW;

            Bitmap selIcon = GetCachedIcon(sel);
            int titleX = metaX;
            if (selIcon != null)
            {
                int isz = S(24);
                g.DrawImage(selIcon, new Rectangle(metaX, metaY, isz, isz));
                titleX += isz + S(10);
            }
            DrawCrispText(g, sel.ProcessName, _fontTitle, new Rectangle(titleX, metaY, metaW - (titleX - metaX), S(24)), _theme.Text, TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);

            DrawCrispText(g, sel.Title, _fontRow, new Rectangle(metaX, metaY + S(30), metaW, S(22)), _theme.Subtle, TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);

            int chipY = metaY + S(62);
            int cx = metaX;
            cx = DrawStatChip(g, cx, chipY, "WS " + sel.WorkspaceDisplay, _theme.Rose) + S(8);
            cx = DrawStatChip(g, cx, chipY, "Mon " + (sel.MonitorIndex + 1), _theme.Foam) + S(8);
            if (!string.IsNullOrEmpty(sel.StateType))
                cx = DrawStatChip(g, cx, chipY, sel.StateType, sel.IsFloating ? _theme.Gold : _theme.Pine) + S(8);
            DrawStatChip(g, cx, chipY, string.Format("{0}\u00d7{1}", sel.Width, sel.Height), _theme.Subtle);
        }

        private void DrawWindowRow(Graphics g, FilteredWindowEntry entry, Rectangle row, bool selected, bool hovered)
        {
            OverviewWindow w = entry.Window;
            Color fill = selected
                ? _theme.Overlay
                : (hovered ? OverviewTheme.Blend(_theme.Surface, _theme.Overlay, 0.55f) : Color.FromArgb(140, _theme.Base));
            using (GraphicsPath rp = CreateRoundedRect(row, _squareCorners ? 0f : S(9)))
            using (SolidBrush fb = new SolidBrush(fill))
            {
                g.FillPath(fb, rp);
                if (selected)
                {
                    using (LinearGradientBrush grad = new LinearGradientBrush(row, _theme.Rose, _theme.Iris, 0f))
                    using (Pen bp = new Pen(grad, 1.5f))
                        g.DrawPath(bp, rp);
                }
            }

            // Workspace badge
            Rectangle wsPill = new Rectangle(row.Left + S(10), row.Top + (row.Height - S(28)) / 2, S(28), S(28));
            using (GraphicsPath wp = CreateRoundedRect(wsPill, _squareCorners ? 0f : S(7)))
            using (SolidBrush wb = new SolidBrush(selected ? _theme.Rose : (w.IsScratchpad ? Color.FromArgb(55, _theme.Iris) : _theme.Surface)))
                g.FillPath(wb, wp);
            Color wsFg = selected ? _theme.Base : (w.IsScratchpad ? _theme.Iris : _theme.Subtle);
            DrawCrispText(g, w.WorkspaceDisplay, _fontBadge, wsPill, wsFg, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);

            // Real App Icon (or monogram fallback)
            int iconSize = S(24);
            Rectangle iconRect = new Rectangle(wsPill.Right + S(10), row.Top + (row.Height - iconSize) / 2, iconSize, iconSize);
            Bitmap ic = GetCachedIcon(w);
            if (ic != null)
            {
                g.DrawImage(ic, iconRect);
            }
            else
            {
                using (GraphicsPath ip = CreateRoundedRect(iconRect, _squareCorners ? 0f : S(6)))
                using (SolidBrush ib = new SolidBrush(_theme.Surface))
                    g.FillPath(ib, ip);
                string mono = !string.IsNullOrEmpty(w.ProcessName) ? w.ProcessName.Substring(0, 1).ToUpperInvariant() : "?";
                DrawCrispText(g, mono, _fontBadge, iconRect, _theme.Foam, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
            }

            int tx = iconRect.Right + S(10);
            int rightPad = S(10);

            // State badge on right if focused / floating / fullscreen
            string stateTag = w.HasFocus ? "\u25cf foco" : (w.IsScratchpad ? "scratchpad" : (w.IsFloating ? "floating" : (w.IsFullscreen ? "fullscreen" : string.Empty)));
            if (!string.IsNullOrEmpty(stateTag))
            {
                Color tagCol = w.HasFocus ? _theme.Pine : (w.IsScratchpad ? _theme.Iris : _theme.Gold);
                Size tagSz = MeasureCrispText(g, stateTag, _fontCardMeta);
                int tagW = tagSz.Width + S(12);
                Rectangle tagR = new Rectangle(row.Right - tagW - S(10), row.Top + S(8), tagW, S(18));
                using (GraphicsPath tp = CreateRoundedRect(tagR, _squareCorners ? 0f : S(5)))
                using (SolidBrush tb = new SolidBrush(Color.FromArgb(35, tagCol)))
                    g.FillPath(tb, tp);
                DrawCrispText(g, stateTag, _fontCardMeta, tagR, tagCol, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
                rightPad += tagW + S(8);
            }

            int tw = Math.Max(S(40), row.Right - tx - rightPad);
            DrawHighlightedText(g, w.ProcessName, selected ? _fontRowBold : _fontRow, _fontRowBold, new Rectangle(tx, row.Top + S(8), tw, S(20)), selected ? _theme.Text : _theme.Subtle, _theme.Gold, entry.ProcessMatchIndices);
            DrawHighlightedText(g, w.Title, _fontMeta, _fontCardMeta, new Rectangle(tx, row.Bottom - S(24), row.Right - tx - S(12), S(18)), _theme.Muted, _theme.Gold, entry.TitleMatchIndices);
        }

        private void DrawHighlightedText(Graphics g, string text, Font font, Font hlFont, Rectangle bounds, Color baseColor, Color hlColor, int[] matchIndices)
        {
            if (string.IsNullOrEmpty(text) || bounds.Width <= 4) return;
            if (matchIndices == null || matchIndices.Length == 0)
            {
                DrawCrispText(g, text, font, bounds, baseColor, TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);
                return;
            }

            HashSet<int> hlSet = new HashSet<int>(matchIndices);
            int x = bounds.Left;
            int maxX = bounds.Right;
            int idx = 0;

            while (idx < text.Length && x < maxX)
            {
                bool isHl = hlSet.Contains(idx);
                int runStart = idx;
                while (idx < text.Length && hlSet.Contains(idx) == isHl) idx++;
                string seg = text.Substring(runStart, idx - runStart);
                Font useFont = isHl ? hlFont : font;
                Size segSz = MeasureCrispText(g, seg, useFont);
                int avail = maxX - x;
                if (segSz.Width <= avail)
                {
                    DrawCrispText(g, seg, useFont, new Rectangle(x, bounds.Top, segSz.Width + 2, bounds.Height), isHl ? hlColor : baseColor, TextFormatFlags.VerticalCenter);
                    x += segSz.Width;
                }
                else
                {
                    DrawCrispText(g, seg, useFont, new Rectangle(x, bounds.Top, avail, bounds.Height), isHl ? hlColor : baseColor, TextFormatFlags.VerticalCenter | TextFormatFlags.EndEllipsis);
                    break;
                }
            }
        }

        private void DrawDragGhost(Graphics g)
        {
            string targetLabel = (_dragHoverWsIdx >= 0 && _dragHoverWsIdx < _controller.Workspaces.Count)
                ? (" \u2192 WS " + _controller.Workspaces[_dragHoverWsIdx].DisplayName)
                : " (solte em um workspace)";
            string text = ShortAppLabel(_dragCandidateWin) + targetLabel;
            Size sz = MeasureCrispText(g, text, _fontBadge);
            int w = sz.Width + S(28);
            int h = S(30);
            Rectangle r = new Rectangle(_dragCurrPt.X + S(14), _dragCurrPt.Y + S(10), w, h);

            using (GraphicsPath gp = CreateRoundedRect(r, _squareCorners ? 0f : S(8)))
            using (SolidBrush sb = new SolidBrush(Color.FromArgb(240, _theme.Overlay)))
            using (Pen pen = new Pen(_dragHoverWsIdx >= 0 ? _theme.Foam : _theme.Rose, 1.6f))
            {
                g.FillPath(sb, gp);
                g.DrawPath(pen, gp);
            }
            DrawCrispText(g, text, _fontBadge, r, _theme.Text, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
        }

        private void DrawFooter(Graphics g)
        {
            string[][] hints = _controller.ViewMode == OverviewViewMode.Grid
                ? new[]
                {
                    new[] { "HJKL", "navegar" },
                    new[] { "1-9", "pular" },
                    new[] { "~", "scratchpad" },
                    new[] { "Arrastar", "mover janela" },
                    new[] { "Tab / a-z", "busca fuzzy" },
                    new[] { "Esc", "sair" }
                }
                : new[]
                {
                    new[] { "^J/^K", "navegar" },
                    new[] { "Enter", "focar" },
                    new[] { "^M", "puxar" },
                    new[] { "^1-9", "mover WS" },
                    new[] { "^S", "scratchpad" },
                    new[] { "^X", "fechar" },
                    new[] { "Tab", "grid" }
                };

            // Measure total pill strip width to center cleanly
            int totalW = 0;
            int itemGap = S(16);
            int[] itemWidths = new int[hints.Length];
            int[] keyWidths = new int[hints.Length];
            for (int i = 0; i < hints.Length; i++)
            {
                Size ks = MeasureCrispText(g, hints[i][0], _fontKeycap);
                Size ls = MeasureCrispText(g, hints[i][1], _fontCardMeta);
                keyWidths[i] = ks.Width + S(12);
                itemWidths[i] = keyWidths[i] + S(6) + ls.Width;
                totalW += itemWidths[i];
                if (i > 0) totalW += itemGap;
            }

            Rectangle pillBgRect = new Rectangle(
                Math.Max(S(16), (ClientSize.Width - totalW - S(32)) / 2),
                _footerRect.Top + S(4),
                Math.Min(ClientSize.Width - S(32), totalW + S(32)),
                _footerRect.Height - S(8));

            using (GraphicsPath fp = CreateRoundedRect(pillBgRect, _squareCorners ? 0f : S(10)))
            using (SolidBrush fb = new SolidBrush(Color.FromArgb(_theme.IsSolid ? 255 : 222, _theme.Surface)))
            using (Pen fpen = new Pen(Color.FromArgb(120, _theme.Overlay), 1f))
            {
                g.FillPath(fb, fp);
                g.DrawPath(fpen, fp);
            }

            int x = pillBgRect.Left + (pillBgRect.Width - totalW) / 2;
            int cy = pillBgRect.Top + pillBgRect.Height / 2;
            int kh = S(20);
            for (int i = 0; i < hints.Length; i++)
            {
                Rectangle kr = new Rectangle(x, cy - kh / 2, keyWidths[i], kh);
                using (GraphicsPath kp = CreateRoundedRect(kr, _squareCorners ? 0f : S(5)))
                using (SolidBrush kb = new SolidBrush(_theme.Base))
                using (Pen kpen = new Pen(Color.FromArgb(100, _theme.Muted), 1f))
                {
                    g.FillPath(kb, kp);
                    g.DrawPath(kpen, kp);
                }
                DrawCrispText(g, hints[i][0], _fontKeycap, kr, _theme.Rose, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);

                int lx = kr.Right + S(6);
                int lw = itemWidths[i] - keyWidths[i] - S(6);
                DrawCrispText(g, hints[i][1], _fontCardMeta, new Rectangle(lx, pillBgRect.Top, lw + S(4), pillBgRect.Height), _theme.Subtle, TextFormatFlags.VerticalCenter);
                x += itemWidths[i] + itemGap;
            }
        }

        private void UpdateLayout()
        {
            int w = ClientSize.Width;
            int h = ClientSize.Height;
            if (w < 200 || h < 200) return;

            int outerX = Math.Max(S(28), (int)(w * 0.042));
            int topY = S(22);
            int hdrH = S(48);
            int ftrH = S(42);
            int contentW = Math.Min(w - outerX * 2, S(1480));
            int contentX = (w - contentW) / 2;

            _headerRect = new Rectangle(contentX, topY, contentW, hdrH);
            _modePillRect = new Rectangle(_headerRect.Right - S(156), _headerRect.Top + S(10), S(144), S(28));
            _footerRect = new Rectangle(contentX, h - ftrH - S(16), contentW, ftrH);
            _bodyRect = new Rectangle(contentX, _headerRect.Bottom + S(14), contentW, Math.Max(S(200), _footerRect.Top - _headerRect.Bottom - S(26)));

            // List mode centered panel
            int lpW = Math.Min(contentW, S(1160));
            int lpH = Math.Min(_bodyRect.Height, S(680));
            _listPanelRect = new Rectangle((w - lpW) / 2, _bodyRect.Top + (_bodyRect.Height - lpH) / 2, lpW, lpH);
            int listW = (int)(lpW * 0.48);
            _listRect = new Rectangle(_listPanelRect.Left, _listPanelRect.Top, listW, _listPanelRect.Height);
            _mapRect = new Rectangle(_listRect.Right, _listPanelRect.Top, _listPanelRect.Width - listW, _listPanelRect.Height);

            // Grid Expo layout: aspect-ratio-locked cards grouped by monitor rows!
            _rowHeaderRects.Clear();
            _cardRects.Clear();
            _cardCanvasRects.Clear();

            IList<OverviewGridRow> rows = _controller.GridRows;
            int rowCount = rows.Count;
            if (rowCount == 0) return;

            int colGap = S(14) + (int)Math.Round((1f - _animProgress) * S(18));
            int rowGap = S(16) + (int)Math.Round((1f - _animProgress) * S(18));
            int rowHdrH = S(22);
            int cardPad = S(10);
            int cardHdrH = S(28);
            int cardFooterH = S(24);
            int cardChromeH = cardHdrH + cardFooterH + S(14);

            // Determine uniform card width that fits BOTH horizontally and vertically without breaking aspect ratios
            int maxCols = _controller.ComputeGridColumns();
            int maxCardWByWidth = (contentW - colGap * Math.Max(0, maxCols - 1)) / Math.Max(1, maxCols);

            // Compute total required vertical height at a given card width
            double sumAspect = 0.0;
            int totalFixedH = 0;
            for (int r = 0; r < rowCount; r++)
            {
                OverviewGridRow row = rows[r];
                if (!string.IsNullOrEmpty(row.Label)) totalFixedH += rowHdrH + S(6);
                if (r > 0) totalFixedH += rowGap;

                double rowMaxInvAspect = 0.5625; // 16:9 default
                for (int c = 0; c < row.WorkspaceIndices.Count; c++)
                {
                    OverviewWorkspace ws = _controller.Workspaces[row.WorkspaceIndices[c]];
                    double inv = (double)ws.MonitorHeight / Math.Max(1, ws.MonitorWidth);
                    if (inv > rowMaxInvAspect) rowMaxInvAspect = inv;
                }
                sumAspect += rowMaxInvAspect;
                totalFixedH += cardChromeH;
            }

            int availForCanvases = Math.Max(S(140), _bodyRect.Height - totalFixedH);
            int maxCanvasWByHeight = (int)Math.Floor(availForCanvases / Math.Max(0.5, sumAspect));
            int maxCardWByHeight = maxCanvasWByHeight + cardPad * 2;

            int cardW = Math.Max(S(180), Math.Min(maxCardWByWidth, maxCardWByHeight));
            int canvasW = Math.Max(S(120), cardW - cardPad * 2);

            // Compute exact total block height to center vertically in _bodyRect
            int[] rowCardHeights = new int[rowCount];
            int totalBlockH = 0;
            for (int r = 0; r < rowCount; r++)
            {
                OverviewGridRow row = rows[r];
                if (!string.IsNullOrEmpty(row.Label)) totalBlockH += rowHdrH + S(6);
                if (r > 0) totalBlockH += rowGap;

                int maxCH = S(100);
                for (int c = 0; c < row.WorkspaceIndices.Count; c++)
                {
                    OverviewWorkspace ws = _controller.Workspaces[row.WorkspaceIndices[c]];
                    int ch = (int)Math.Round(canvasW * ((double)ws.MonitorHeight / Math.Max(1, ws.MonitorWidth)));
                    if (ch > maxCH) maxCH = ch;
                }
                rowCardHeights[r] = maxCH + cardChromeH;
                totalBlockH += rowCardHeights[r];
            }

            int curY = _bodyRect.Top + Math.Max(0, (_bodyRect.Height - totalBlockH) / 2);

            for (int r = 0; r < rowCount; r++)
            {
                OverviewGridRow row = rows[r];
                int cols = row.WorkspaceIndices.Count;
                int rowTotalW = cols * cardW + Math.Max(0, cols - 1) * colGap;
                int startX = _bodyRect.Left + (_bodyRect.Width - rowTotalW) / 2;

                if (!string.IsNullOrEmpty(row.Label))
                {
                    _rowHeaderRects.Add(new Rectangle(startX, curY, rowTotalW, rowHdrH));
                    curY += rowHdrH + S(6);
                }
                else
                {
                    _rowHeaderRects.Add(Rectangle.Empty);
                }

                int cardH = rowCardHeights[r];
                int maxCanvasH = cardH - cardChromeH;
                for (int c = 0; c < cols; c++)
                {
                    int wsIdx = row.WorkspaceIndices[c];
                    OverviewWorkspace ws = _controller.Workspaces[wsIdx];
                    Rectangle cardRect = new Rectangle(startX + c * (cardW + colGap), curY, cardW, cardH);

                    // Lock inner preview canvas to exact monitor aspect ratio
                    Rectangle canvasArea = new Rectangle(cardRect.Left + cardPad, cardRect.Top + cardHdrH + S(6), canvasW, maxCanvasH);
                    Rectangle canvasRect = FitAspectRect(canvasArea, ws.MonitorWidth, ws.MonitorHeight);

                    _cardRects[wsIdx] = cardRect;
                    _cardCanvasRects[wsIdx] = canvasRect;
                }

                curY += cardH + rowGap;
            }
        }

        private static Rectangle FitAspectRect(Rectangle bounds, int srcW, int srcH)
        {
            if (bounds.Width <= 4 || bounds.Height <= 4 || srcW <= 0 || srcH <= 0)
                return bounds;
            double aspect = (double)srcW / srcH;
            int w = bounds.Width;
            int h = (int)Math.Round(w / aspect);
            if (h > bounds.Height)
            {
                h = bounds.Height;
                w = (int)Math.Round(h * aspect);
            }
            return new Rectangle(bounds.X + (bounds.Width - w) / 2, bounds.Y + (bounds.Height - h) / 2, Math.Max(8, w), Math.Max(8, h));
        }

        private static RectangleF ComputeWindowPreviewRect(Rectangle canvas, OverviewWorkspace ws, OverviewWindow w)
        {
            float rx = (float)(w.X - ws.MonitorX) / Math.Max(1, ws.MonitorWidth);
            float ry = (float)(w.Y - ws.MonitorY) / Math.Max(1, ws.MonitorHeight);
            float rw = (float)w.Width / Math.Max(1, ws.MonitorWidth);
            float rh = (float)w.Height / Math.Max(1, ws.MonitorHeight);

            float left = canvas.Left + Math.Max(0f, Math.Min(0.95f, rx)) * canvas.Width + 1.5f;
            float top = canvas.Top + Math.Max(0f, Math.Min(0.95f, ry)) * canvas.Height + 1.5f;
            float width = Math.Max(10f, Math.Min(canvas.Right - left - 1.5f, rw * canvas.Width - 3f));
            float height = Math.Max(8f, Math.Min(canvas.Bottom - top - 1.5f, rh * canvas.Height - 3f));
            return new RectangleF(left, top, width, height);
        }

        private int HitTestCard(int x, int y)
        {
            foreach (KeyValuePair<int, Rectangle> kv in _cardRects)
                if (kv.Value.Contains(x, y)) return kv.Key;
            return -1;
        }

        private OverviewWindow HitTestWindowInCard(int wsIdx, int x, int y)
        {
            if (wsIdx < 0 || wsIdx >= _controller.Workspaces.Count) return null;
            Rectangle canvas;
            if (!_cardCanvasRects.TryGetValue(wsIdx, out canvas) || !canvas.Contains(x, y))
                return null;

            OverviewWorkspace ws = _controller.Workspaces[wsIdx];
            // Check from topmost (floating/focused) to bottom
            for (int i = ws.Windows.Count - 1; i >= 0; i--)
            {
                OverviewWindow w = ws.Windows[i];
                if (ComputeWindowPreviewRect(canvas, ws, w).Contains(x, y))
                    return w;
            }
            return ws.Windows.Count > 0 ? ws.Windows[0] : null;
        }

        private int HitTestListRow(int x, int y)
        {
            if (!_listRect.Contains(x, y)) return -1;
            int rowH = S(58), gap = S(6), pad = S(12);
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
            int total = S(24) + n * S(58) + Math.Max(0, n - 1) * S(6);
            return Math.Max(0, total - _listRect.Height);
        }

        private void EnsureListRowVisible(int index)
        {
            if (index < 0) { _listScroll = 0; return; }
            int pad = S(12), rowH = S(58), stride = rowH + S(6);
            int top = pad + index * stride;
            int bot = top + rowH + pad;
            if (top - pad < _listScroll) _listScroll = Math.Max(0, top - pad);
            else if (bot > _listScroll + _listRect.Height) _listScroll = Math.Min(ComputeMaxListScroll(), bot - _listRect.Height);
        }

        private void ReloadConfigAssets(bool force)
        {
            try
            {
                DateTime tw = File.Exists(_themePath) ? File.GetLastWriteTimeUtc(_themePath) : DateTime.MinValue;
                if (force || tw != _themeWriteUtc)
                {
                    _theme = OverviewTheme.LoadFromFile(_themePath);
                    _themeWriteUtc = tw;
                }
            }
            catch { }

            try
            {
                DateTime cw = File.Exists(_cornersPath) ? File.GetLastWriteTimeUtc(_cornersPath) : DateTime.MinValue;
                if (force || cw != _cornersWriteUtc)
                {
                    _squareCorners = OverviewTheme.LoadIsSquareCorners(_cornersPath);
                    _cornersWriteUtc = cw;
                }
            }
            catch { }

            try
            {
                DateTime gw = File.Exists(_glazeConfigPath) ? File.GetLastWriteTimeUtc(_glazeConfigPath) : DateTime.MinValue;
                if (force || gw != _glazeCfgWriteUtc)
                {
                    _topology = OverviewParser.LoadTopologyFromGlazeConfig(_glazeConfigPath);
                    _glazeCfgWriteUtc = gw;
                }
            }
            catch { }
        }

        private void ReplaceThumbnails(Dictionary<string, Bitmap> incoming, bool merge)
        {
            if (incoming == null) return;
            if (!merge) ClearThumbnails();
            foreach (KeyValuePair<string, Bitmap> kv in incoming)
            {
                if (kv.Value == null) continue;
                Bitmap old;
                if (_wsThumbs.TryGetValue(kv.Key, out old) && old != null) old.Dispose();
                _wsThumbs[kv.Key] = kv.Value;
            }
        }

        private void ClearThumbnails()
        {
            foreach (Bitmap b in _wsThumbs.Values)
                if (b != null) b.Dispose();
            _wsThumbs.Clear();
        }

        private Bitmap GetCachedIcon(OverviewWindow w)
        {
            if (w == null) return null;
            string key = IconKeyFor(w);
            if (string.IsNullOrEmpty(key)) return null;
            lock (_appIcons)
            {
                Bitmap b;
                return _appIcons.TryGetValue(key, out b) ? b : null;
            }
        }

        private static string IconKeyFor(OverviewWindow w)
        {
            if (w == null) return string.Empty;
            return !string.IsNullOrEmpty(w.ProcessName) ? w.ProcessName.ToLowerInvariant() : w.Id;
        }

        private static string ShortAppLabel(OverviewWindow w)
        {
            if (w == null) return string.Empty;
            string p = w.ProcessName ?? string.Empty;
            if (string.Equals(p, "wezterm-gui", StringComparison.OrdinalIgnoreCase)) return "WezTerm";
            if (string.Equals(p, "zen", StringComparison.OrdinalIgnoreCase)) return "Zen";
            if (string.Equals(p, "Code", StringComparison.OrdinalIgnoreCase)) return "VS Code";
            return p;
        }

        private static Bitmap CloneBitmapSafe(Bitmap src)
        {
            if (src == null) return null;
            try { return new Bitmap(src); }
            catch { return null; }
        }

        private static void DisposeDict(Dictionary<string, Bitmap> dict)
        {
            if (dict == null) return;
            foreach (Bitmap b in dict.Values)
                if (b != null) b.Dispose();
            dict.Clear();
        }

        private void ForceForeground()
        {
            try
            {
                IntPtr fg = GetForegroundWindow();
                uint fgPid;
                uint fgTid = fg != IntPtr.Zero ? GetWindowThreadProcessId(fg, out fgPid) : 0;
                uint myTid = GetCurrentThreadId();
                bool attached = false;
                if (fgTid != 0 && fgTid != myTid)
                    attached = AttachThreadInput(fgTid, myTid, true);
                try
                {
                    BringWindowToTop(Handle);
                    SetForegroundWindow(Handle);
                    Activate();
                    Focus();
                }
                finally
                {
                    if (attached) AttachThreadInput(fgTid, myTid, false);
                }
            }
            catch
            {
                try { Activate(); Focus(); SetForegroundWindow(Handle); } catch { }
            }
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
            if (k == (Keys.Control | Keys.D1)) return "Ctrl1";
            if (k == (Keys.Control | Keys.D2)) return "Ctrl2";
            if (k == (Keys.Control | Keys.D3)) return "Ctrl3";
            if (k == (Keys.Control | Keys.D4)) return "Ctrl4";
            if (k == (Keys.Control | Keys.D5)) return "Ctrl5";
            if (k == (Keys.Control | Keys.D6)) return "Ctrl6";
            if (k == (Keys.Control | Keys.D7)) return "Ctrl7";
            if (k == (Keys.Control | Keys.D8)) return "Ctrl8";
            if (k == (Keys.Control | Keys.D9)) return "Ctrl9";
            return null;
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

        private static void DrawCrispText(Graphics g, string text, Font font, Rectangle bounds, Color color, TextFormatFlags extraFlags)
        {
            if (string.IsNullOrEmpty(text) || bounds.Width <= 1 || bounds.Height <= 1) return;
            TextFormatFlags flags = TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine | TextFormatFlags.NoPadding | extraFlags;
            TextRenderer.DrawText(g, text, font, bounds, color, flags);
        }

        private static Size MeasureCrispText(Graphics g, string text, Font font)
        {
            if (string.IsNullOrEmpty(text)) return Size.Empty;
            return TextRenderer.MeasureText(g, text, font, new Size(4000, 200), TextFormatFlags.NoPrefix | TextFormatFlags.SingleLine | TextFormatFlags.NoPadding);
        }

        private void RebuildFonts(float scale)
        {
            DisposeFonts();
            string uiFam = ResolveFont(new[] { "Inter", "Segoe UI", "Arial" });
            string monoFam = ResolveFont(new[] { "JetBrainsMono NF", "JetBrainsMono Nerd Font", "JetBrains Mono", "Cascadia Mono", "Consolas", uiFam });

            float pxScale = Math.Max(1.0f, scale);
            _fontTitle = new Font(uiFam, 14.5f * pxScale, FontStyle.Bold, GraphicsUnit.Pixel);
            _fontSearch = new Font(uiFam, 14.5f * pxScale, FontStyle.Regular, GraphicsUnit.Pixel);
            _fontSearchItalic = new Font(uiFam, 14.0f * pxScale, FontStyle.Italic, GraphicsUnit.Pixel);
            _fontSection = new Font(uiFam, 11.0f * pxScale, FontStyle.Bold, GraphicsUnit.Pixel);
            _fontBadge = new Font(uiFam, 12.0f * pxScale, FontStyle.Bold, GraphicsUnit.Pixel);
            _fontCardTitle = new Font(uiFam, 12.5f * pxScale, FontStyle.Bold, GraphicsUnit.Pixel);
            _fontCardMeta = new Font(uiFam, 11.0f * pxScale, FontStyle.Regular, GraphicsUnit.Pixel);
            _fontRowBold = new Font(uiFam, 13.0f * pxScale, FontStyle.Bold, GraphicsUnit.Pixel);
            _fontRow = new Font(uiFam, 13.0f * pxScale, FontStyle.Regular, GraphicsUnit.Pixel);
            _fontMeta = new Font(uiFam, 11.5f * pxScale, FontStyle.Regular, GraphicsUnit.Pixel);
            _fontKeycap = new Font(monoFam, 11.0f * pxScale, FontStyle.Bold, GraphicsUnit.Pixel);
            _fontEmptyNum = new Font(monoFam, 34.0f * pxScale, FontStyle.Bold, GraphicsUnit.Pixel);
        }

        private void DisposeFonts()
        {
            Font[] all = { _fontTitle, _fontSearch, _fontSearchItalic, _fontSection, _fontBadge, _fontCardTitle, _fontCardMeta, _fontRowBold, _fontRow, _fontMeta, _fontKeycap, _fontEmptyNum };
            for (int i = 0; i < all.Length; i++)
                if (all[i] != null) all[i].Dispose();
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

        private static string ResolveFont(string[] cands)
        {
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

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                _animTimer.Dispose();
                _caretTimer.Dispose();
                _signalTimer.Dispose();
                DisposeFonts();
                ClearThumbnails();
                lock (_appIcons) { DisposeDict(_appIcons); }
                if (_cachedBackdrop != null) { _cachedBackdrop.Dispose(); _cachedBackdrop = null; }
                if (_wallpaper != null) { _wallpaper.Dispose(); _wallpaper = null; }
            }
            base.Dispose(disposing);
        }
    }
}
