using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

namespace GlazePaletteSwitcher
{
    internal sealed partial class SwitcherForm : Form
    {
        [DllImport("user32.dll")]
        private static extern IntPtr GetForegroundWindow();

        [DllImport("user32.dll")]
        private static extern bool SetForegroundWindow(IntPtr hWnd);

        [DllImport("user32.dll")]
        private static extern IntPtr MonitorFromWindow(IntPtr hwnd, uint dwFlags);

        [DllImport("shcore.dll")]
        private static extern int GetDpiForMonitor(IntPtr hmonitor, int dpiType, out uint dpiX, out uint dpiY);

        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

        private const uint MONITOR_DEFAULTTONEAREST = 2;
        private const int MDT_EFFECTIVE_DPI = 0;
        private const int DWMWA_WINDOW_CORNER_PREFERENCE = 33;
        private const int DWMWCP_DONOTROUND = 1;
        private const int DWMWCP_ROUND = 2;

        // Cached fonts (zero per-frame HFONT allocations)
        private readonly string _fontFamilyName;
        private readonly Font _fontSearch;
        private readonly Font _fontSearchPlaceholder;
        private readonly Font _fontBadge;
        private readonly Font _fontRowRegular;
        private readonly Font _fontRowBold;
        private readonly Font _fontPill;
        private readonly Font _fontTitle;
        private readonly Font _fontMeta;
        private readonly Font _fontFooter;
        private readonly Font _fontFooterBold;
        private readonly Font _fontEmpty;
        private bool _squareCorners;
        private bool _lightVariant;
        private bool _wallpaperMode;
        private bool _usingDwmRoundCorners;
        private bool _hoveredCornerToggle;
        private bool _hoveredVariantToggle;
        private bool _hoveredWallpaperToggle;
        private bool _applyingCorners;
        private bool _applyingWallpaper;
        private string _cornerStatusText;
        private bool _cornerStatusIsError;
        private int _cornerNoticeTicks;

        private SwitcherController _controller;
        private WallpaperPickerController _wallpaperController;
        private readonly BorderPreviewClient _borderClient;
        private readonly string _repoRoot;
        private readonly SwitcherOptions _options;
        private readonly EventWaitHandle _closeSignal;
        private readonly Action<string> _log;
        private readonly string _workshopDir;
        private readonly string _weConfigPath;

        private readonly System.Windows.Forms.Timer _fadeTimer;
        private readonly System.Windows.Forms.Timer _signalTimer;
        private readonly System.Windows.Forms.Timer _caretTimer;
        private readonly System.Windows.Forms.Timer _autoCloseTimer;

        private readonly Dictionary<string, Bitmap> _thumbnailCache = new Dictionary<string, Bitmap>(StringComparer.OrdinalIgnoreCase);
        private readonly HashSet<string> _thumbnailRequested = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        private float _scale = 1.0f;
        private int _scrollOffset;
        private int _hoveredIndex = -1;
        private bool _caretVisible = true;
        private float _progressPhase;
        private bool _shown;
        private bool _closing;
        private bool _fadingOut;
        private bool _hiddenForApply;
        private readonly Stopwatch _fadeWatch = new Stopwatch();

        // Cached layout rects (computed on resize / paint)
        private Rectangle _searchRect;
        private Rectangle _wallpaperToggleRect;
        private Rectangle _variantToggleRect;
        private Rectangle _cornerToggleRect;
        private Rectangle _listRect;
        private Rectangle _previewRect;
        private Rectangle _footerRect;

        public SwitcherForm(
            SwitcherController controller,
            BorderPreviewClient borderClient,
            string repoRoot,
            SwitcherOptions options,
            EventWaitHandle closeSignal,
            Action<string> log)
        {
            _controller = controller;
            _borderClient = borderClient;
            _repoRoot = repoRoot;
            _options = options ?? new SwitcherOptions();
            _closeSignal = closeSignal;
            _log = log ?? delegate { };
            _workshopDir = WallpaperPreviewResolver.DefaultWorkshopDir();
            _weConfigPath = WallpaperPreviewResolver.DefaultWallpaperEngineConfigPath();

            IntPtr fgHwnd = GetForegroundWindow();
            Screen targetScreen = fgHwnd != IntPtr.Zero
                ? Screen.FromHandle(fgHwnd)
                : Screen.FromPoint(Cursor.Position);
            Rectangle workArea = targetScreen.WorkingArea;

            _scale = ResolveMonitorScale(fgHwnd);
            _squareCorners = IsSquareCornerMode();
            _activeLight = _lightVariant = IsLightVariantMode();
            _fontFamilyName = ResolveFontFamilyName();
            _fontSearch = new Font(_fontFamilyName, 11f, FontStyle.Regular, GraphicsUnit.Point);
            _fontSearchPlaceholder = new Font(_fontFamilyName, 11f, FontStyle.Italic, GraphicsUnit.Point);
            _fontBadge = new Font(_fontFamilyName, 8.5f, FontStyle.Bold, GraphicsUnit.Point);
            _fontRowRegular = new Font(_fontFamilyName, 10f, FontStyle.Regular, GraphicsUnit.Point);
            _fontRowBold = new Font(_fontFamilyName, 10f, FontStyle.Bold, GraphicsUnit.Point);
            _fontPill = new Font(_fontFamilyName, 7.5f, FontStyle.Bold, GraphicsUnit.Point);
            _fontTitle = new Font(_fontFamilyName, 12f, FontStyle.Bold, GraphicsUnit.Point);
            _fontMeta = new Font(_fontFamilyName, 8.5f, FontStyle.Regular, GraphicsUnit.Point);
            _fontFooter = new Font(_fontFamilyName, 8.5f, FontStyle.Regular, GraphicsUnit.Point);
            _fontFooterBold = new Font(_fontFamilyName, 8.5f, FontStyle.Bold, GraphicsUnit.Point);
            _fontEmpty = new Font(_fontFamilyName, 10f, FontStyle.Regular, GraphicsUnit.Point);

            _fadeTimer = new System.Windows.Forms.Timer { Interval = 16 };
            _fadeTimer.Tick += OnFadeTick;

            _signalTimer = new System.Windows.Forms.Timer { Interval = 40 };
            _signalTimer.Tick += OnPollCloseSignal;

            _caretTimer = new System.Windows.Forms.Timer { Interval = 500 };
            _caretTimer.Tick += delegate
            {
                _caretVisible = !_caretVisible;
                if (_controller.Mode == SwitcherMode.Applying || _applyingCorners || _applyingWallpaper)
                {
                    _progressPhase = (_progressPhase + 0.12f) % 1.0f;
                    Invalidate(_footerRect);
                }
                else
                {
                    if (_cornerNoticeTicks > 0)
                    {
                        _cornerNoticeTicks--;
                        if (_cornerNoticeTicks == 0)
                        {
                            _cornerStatusText = null;
                            _cornerStatusIsError = false;
                            Invalidate(_footerRect);
                        }
                    }
                    Invalidate(_searchRect);
                }
            };

            if (_options.AutoCloseMs > 0)
            {
                _autoCloseTimer = new System.Windows.Forms.Timer { Interval = _options.AutoCloseMs };
                _autoCloseTimer.Tick += delegate
                {
                    _autoCloseTimer.Stop();
                    if (!Busy)
                        CloseSafely();
                };
            }

            int width = Math.Min((int)(workArea.Width * 0.85), S(780));
            int height = Math.Min((int)(workArea.Height * 0.85), S(464));
            int x = workArea.X + (workArea.Width - width) / 2;
            int y = workArea.Y + (workArea.Height - height) / 2;

            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            Bounds = new Rectangle(x, y, width, height);
            TopMost = true;
            ShowInTaskbar = false;
            KeyPreview = true;
            Opacity = 0.0;
            DoubleBuffered = true;
            Text = _options.Page == SettingsPage.Palettes ? "GlazeWM Palette Switcher" : "Settings Center";

            PalettePreset initial = _controller.VisualThemePreset;
            BackColor = initial != null ? initial.Background : ColorTranslator.FromHtml("#1d2021");

            SetStyle(
                ControlStyles.AllPaintingInWmPaint |
                ControlStyles.UserPaint |
                ControlStyles.OptimizedDoubleBuffer |
                ControlStyles.ResizeRedraw,
                true);

            UpdateLayoutRects();
            ApplyRoundedRegion();
        }

        protected override CreateParams CreateParams
        {
            get
            {
                CreateParams cp = base.CreateParams;
                // WS_EX_TOOLWINDOW hides from Alt+Tab while preserving keyboard focus
                cp.ExStyle |= 0x00000080;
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
            OpenPage(_options.Page);
            _fadingOut = false;
            _fadeWatch.Restart();
            _fadeTimer.Start();
            _signalTimer.Start();
            _caretTimer.Start();
            if (_autoCloseTimer != null)
                _autoCloseTimer.Start();
            EnsureSelectedThumbnailAsync(_controller.SelectedPreset);
        }

        protected override void OnDeactivate(EventArgs e)
        {
            base.OnDeactivate(e);
            if (_shown && !_closing && !Busy)
                CloseSafely();
        }

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            UpdateLayoutRects();
            ApplyRoundedRegion();
        }

        protected override bool ProcessCmdKey(ref Message msg, Keys keyData)
        {
            if (MenuKey(keyData)) return true;
            if (InMenu) return base.ProcessCmdKey(ref msg, keyData);
            if (keyData == (Keys.Control | Keys.W))
            {
                if (_controller.Mode != SwitcherMode.Applying && !_applyingCorners && !_applyingWallpaper)
                    ToggleWallpaperMode();
                return true;
            }
            if (keyData == (Keys.Control | Keys.R) && _wallpaperMode)
            {
                if (!_applyingWallpaper)
                    ApplyWallpaperAsync(null, true);
                return true;
            }
            if (keyData == (Keys.Control | Keys.G) && _wallpaperMode)
            {
                if (!_applyingWallpaper && _wallpaperController != null && _wallpaperController.SelectedEntry != null)
                    ExtractWallpaperPaletteAsync(_wallpaperController.SelectedEntry);
                return true;
            }
            if (keyData == (Keys.Control | Keys.B))
            {
                if (_controller.Mode != SwitcherMode.Applying && !_applyingCorners && !_applyingWallpaper)
                    ToggleCornersAsync();
                return true;
            }
            if (keyData == (Keys.Control | Keys.L))
            {
                if (_controller.Mode != SwitcherMode.Applying && !_applyingCorners && !_applyingWallpaper)
                    ToggleVariantMode();
                return true;
            }
            string keyName = MapKeyData(keyData);
            if (keyName != null)
            {
                if (_wallpaperMode)
                    HandleWallpaperOutcome(_wallpaperController.HandleKey(keyName));
                else
                    HandleOutcome(_controller.HandleKey(keyName));
                return true;
            }
            return base.ProcessCmdKey(ref msg, keyData);
        }

        protected override void OnKeyPress(KeyPressEventArgs e)
        {
            base.OnKeyPress(e);
            if (Busy)
            {
                e.Handled = true;
                return;
            }
            if (!char.IsControl(e.KeyChar))
            {
                char letter = char.ToLowerInvariant(e.KeyChar);
                if (!_searching && CurrentQuery.Length == 0 && (letter == 'j' || letter == 'k'))
                    MenuKey(letter == 'j' ? Keys.Down : Keys.Up);
                else if (_menu.Page == SettingsPage.EditPadding || _menu.Page == SettingsPage.EditFocus)
                {
                    e.Handled = true;
                    return;
                }
                else if (letter == '/' && !_searching)
                {
                    _searching = true;
                    Invalidate();
                }
                else if (InMenu)
                {
                    if (_menu.Query.Length < 64) _menu.Filter(_menu.Query + e.KeyChar);
                    Invalidate();
                }
                else if (_wallpaperMode)
                    HandleWallpaperOutcome(_wallpaperController.HandleChar(e.KeyChar));
                else
                    HandleOutcome(_controller.HandleChar(e.KeyChar));
                e.Handled = true;
            }
        }

        protected override void OnMouseWheel(MouseEventArgs e)
        {
            base.OnMouseWheel(e);
            if (Busy) return;
            if (InMenu) { _menu.Move(e.Delta > 0 ? -1 : 1); Invalidate(); return; }
            int step = e.Delta > 0 ? -S(48) : S(48);
            int maxScroll = ComputeMaxScroll();
            _scrollOffset = Math.Max(0, Math.Min(maxScroll, _scrollOffset + step));
            Invalidate();
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            if (Busy) return;
            if (InMenu) { MenuMouse(e, false); return; }
            bool overCorner = _cornerToggleRect.Contains(e.X, e.Y);
            bool overVariant = _variantToggleRect.Contains(e.X, e.Y);
            bool overWall = _wallpaperToggleRect.Contains(e.X, e.Y);
            int idx = (overCorner || overVariant || overWall) ? -1 : HitTestRow(e.X, e.Y);
            bool cornerChanged = overCorner != _hoveredCornerToggle;
            bool variantChanged = overVariant != _hoveredVariantToggle;
            bool wallChanged = overWall != _hoveredWallpaperToggle;
            bool rowChanged = idx != _hoveredIndex;
            if (cornerChanged || variantChanged || wallChanged || rowChanged)
            {
                _hoveredCornerToggle = overCorner;
                _hoveredVariantToggle = overVariant;
                _hoveredWallpaperToggle = overWall;
                _hoveredIndex = idx;
                Cursor = (overCorner || overVariant || overWall || idx >= 0) ? Cursors.Hand : Cursors.Default;
                if (idx >= 0)
                {
                    if (_wallpaperMode)
                        HandleWallpaperOutcome(_wallpaperController.SelectIndex(idx));
                    else
                        HandleOutcome(_controller.SelectIndex(idx));
                }
                else
                {
                    Invalidate();
                }
            }
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            base.OnMouseDown(e);
            if (Busy) return;
            if (InMenu) { MenuMouse(e, true); return; }
            if (e.Button == MouseButtons.Right)
            {
                GoBack();
                return;
            }
            if (e.Button == MouseButtons.Left)
            {
                if (_wallpaperToggleRect.Contains(e.X, e.Y))
                {
                    ToggleWallpaperMode();
                    return;
                }
                if (_variantToggleRect.Contains(e.X, e.Y))
                {
                    ToggleVariantMode();
                    return;
                }
                if (_cornerToggleRect.Contains(e.X, e.Y))
                {
                    ToggleCornersAsync();
                    return;
                }
                int idx = HitTestRow(e.X, e.Y);
                if (idx >= 0)
                {
                    if (_wallpaperMode)
                    {
                        _wallpaperController.SelectIndex(idx);
                        HandleWallpaperOutcome(SwitcherOutcomeKind.ApplyRequested);
                    }
                    else
                    {
                        HandleOutcome(_controller.HandleClick(idx));
                    }
                }
            }
        }

        private void ToggleWallpaperMode()
        {
            if (_wallpaperMode && _menu.Page != SettingsPage.Palettes)
            {
                GoBack();
                return;
            }
            _wallpaperMode = !_wallpaperMode;
            _scrollOffset = 0;
            _hoveredIndex = -1;
            if (_wallpaperMode)
            {
                EnsureWallpaperControllerLoaded();
                EnsureRowVisible(_wallpaperController.SelectedIndex);
                EnsureWallpaperThumbnailAsync(_wallpaperController.SelectedEntry);
            }
            else
            {
                EnsureRowVisible(_controller.SelectedIndex);
            }
            Invalidate();
        }

        private void EnsureWallpaperControllerLoaded()
        {
            string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            string wpDir = Path.Combine(home, "Pictures", "wallpapers");
            string localWpJson = Path.Combine(home, ".config", "colors", "wallpapers.local.json");
            PalettePreset active = _controller.VisualThemePreset;
            string activeId = active != null ? active.Id : "rose-pine-nebula";
            string activeOverride = WallpaperPickerController.ReadActiveOverridePath(localWpJson, activeId);
            List<WallpaperEntry> items = WallpaperPickerController.Discover(wpDir, activeOverride);
            _wallpaperController = new WallpaperPickerController(items);
        }

        private void HandleWallpaperOutcome(SwitcherOutcomeKind kind)
        {
            if (kind == SwitcherOutcomeKind.Close)
            {
                _wallpaperMode = false;
                _scrollOffset = 0;
                _hoveredIndex = -1;
                Invalidate();
                return;
            }
            if (kind == SwitcherOutcomeKind.SelectionChanged)
            {
                EnsureRowVisible(_wallpaperController.SelectedIndex);
                EnsureWallpaperThumbnailAsync(_wallpaperController.SelectedEntry);
                Invalidate();
                return;
            }
            if (kind == SwitcherOutcomeKind.ApplyRequested && _wallpaperController.SelectedEntry != null)
            {
                if (_menu.Page == SettingsPage.Extract) ExtractWallpaperPaletteAsync(_wallpaperController.SelectedEntry);
                else ApplyWallpaperAsync(_wallpaperController.SelectedEntry, false);
            }
        }

        private void EnsureWallpaperThumbnailAsync(WallpaperEntry entry)
        {
            if (entry == null || string.IsNullOrWhiteSpace(entry.FullPath))
                return;

            string path = entry.FullPath;
            RequestThumbnail("wp:" + path, () => path);
        }

        private void ExtractWallpaperPaletteAsync(WallpaperEntry entry)
        {
            if (entry == null || _applyingWallpaper || _applyingCorners || _controller.Mode == SwitcherMode.Applying)
                return;

            if (_options.DryRun)
            {
                _cornerStatusText = "Simulação de extração";
                _cornerNoticeTicks = 6;
                Invalidate();
                return;
            }
            _applyingWallpaper = true;
            _cornerStatusIsError = false;
            _cornerNoticeTicks = 0;
            _cornerStatusText = "Extracting OKLCH palette from " + entry.DisplayName + "...";
            _caretTimer.Interval = 60;
            Invalidate();

            bool useLight = _lightVariant;
            ThreadPool.QueueUserWorkItem(delegate
            {
                bool ok = false;
                string errText = null;
                try
                {
                    string pyExe = FindPythonExe();
                    string scriptPath = Path.Combine(_repoRoot, "scripts", "extract_wallpaper_palette.py");
                    StringBuilder sb = new StringBuilder();
                    sb.Append("\"");
                    sb.Append(scriptPath);
                    sb.Append("\" \"");
                    sb.Append(entry.FullPath);
                    sb.Append("\"");
                    if (useLight) sb.Append(" --light");
                    sb.Append(" --apply");

                    ProcessStartInfo psi = new ProcessStartInfo
                    {
                        FileName = pyExe,
                        Arguments = sb.ToString(),
                        UseShellExecute = false,
                        RedirectStandardOutput = true,
                        RedirectStandardError = true,
                        StandardOutputEncoding = Encoding.UTF8,
                        StandardErrorEncoding = Encoding.UTF8,
                        CreateNoWindow = true
                    };
                    using (Process proc = Process.Start(psi))
                    {
                        if (proc != null)
                        {
                            StringBuilder outBuf = new StringBuilder();
                            StringBuilder errBuf = new StringBuilder();
                            object bufGate = new object();
                            proc.OutputDataReceived += delegate(object s, DataReceivedEventArgs ev)
                            {
                                if (ev.Data != null) { lock (bufGate) { outBuf.AppendLine(ev.Data); } }
                            };
                            proc.ErrorDataReceived += delegate(object s, DataReceivedEventArgs ev)
                            {
                                if (ev.Data != null) { lock (bufGate) { errBuf.AppendLine(ev.Data); } }
                            };
                            proc.BeginOutputReadLine();
                            proc.BeginErrorReadLine();

                            bool exited = proc.WaitForExit(35000);
                            if (exited)
                                Thread.Sleep(80);
                            else
                                try { proc.Kill(); } catch { }
                            try { proc.CancelOutputRead(); } catch { }
                            try { proc.CancelErrorRead(); } catch { }

                            string stdout, stderr;
                            lock (bufGate)
                            {
                                stdout = outBuf.ToString();
                                stderr = errBuf.ToString();
                            }

                            if (exited && proc.ExitCode == 0)
                                ok = true;
                            else
                                errText = SwitcherController.FormatInlineError(!string.IsNullOrWhiteSpace(stderr) ? stderr : stdout);
                        }
                    }
                }
                catch (Exception ex)
                {
                    errText = SwitcherController.FormatInlineError(ex.Message);
                }

                try
                {
                    BeginInvoke((Action)delegate
                    {
                        _applyingWallpaper = false;
                        if (ok)
                        {
                            CloseSafely();
                        }
                        else
                        {
                            _cornerStatusIsError = true;
                            _cornerStatusText = string.IsNullOrWhiteSpace(errText) ? "Failed to extract OKLCH palette" : errText;
                            _cornerNoticeTicks = 45;
                            Invalidate();
                        }
                    });
                }
                catch { }
            });
        }

        private void ApplyWallpaperAsync(WallpaperEntry entry, bool resetDefault)
        {
            if (_applyingWallpaper || _applyingCorners || _controller.Mode == SwitcherMode.Applying)
                return;

            PalettePreset active = _controller.VisualThemePreset;
            string presetId = active != null ? active.Id : "rose-pine-nebula";
            _applyingWallpaper = true;
            _cornerStatusIsError = false;
            _cornerNoticeTicks = 0;
            _cornerStatusText = resetDefault
                ? "Restoring default wallpaper..."
                : ("Applying " + entry.DisplayName + "...");
            _caretTimer.Interval = 60;
            Invalidate();

            ThreadPool.QueueUserWorkItem(delegate
            {
                bool ok = false;
                string errText = null;
                try
                {
                    string scriptPath = Path.Combine(_repoRoot, "scripts", "apply_wallpaper.ps1");
                    string shellExe = FindPowerShellExe();
                    StringBuilder sb = new StringBuilder();
                    sb.Append("-NoProfile -ExecutionPolicy Bypass -File \"");
                    sb.Append(scriptPath);
                    sb.Append("\" -Preset \"");
                    sb.Append(presetId);
                    sb.Append("\" -RepoRoot \"");
                    sb.Append(_repoRoot);
                    sb.Append("\" ");
                    if (resetDefault)
                        sb.Append("-Reset");
                    else
                    {
                        sb.Append("-File \"");
                        sb.Append(entry.FullPath);
                        sb.Append("\"");
                    }
                    if (_options.DryRun) sb.Append(" -DryRun");

                    ProcessStartInfo psi = new ProcessStartInfo
                    {
                        FileName = shellExe,
                        Arguments = sb.ToString(),
                        UseShellExecute = false,
                        RedirectStandardOutput = true,
                        RedirectStandardError = true,
                        StandardOutputEncoding = Encoding.UTF8,
                        StandardErrorEncoding = Encoding.UTF8,
                        CreateNoWindow = true
                    };
                    using (Process proc = Process.Start(psi))
                    {
                        if (proc != null)
                        {
                            StringBuilder outBuf = new StringBuilder();
                            StringBuilder errBuf = new StringBuilder();
                            object bufGate = new object();
                            proc.OutputDataReceived += delegate(object s, DataReceivedEventArgs ev)
                            {
                                if (ev.Data != null) { lock (bufGate) { outBuf.AppendLine(ev.Data); } }
                            };
                            proc.ErrorDataReceived += delegate(object s, DataReceivedEventArgs ev)
                            {
                                if (ev.Data != null) { lock (bufGate) { errBuf.AppendLine(ev.Data); } }
                            };
                            proc.BeginOutputReadLine();
                            proc.BeginErrorReadLine();

                            bool exited = proc.WaitForExit(20000);
                            if (exited)
                                Thread.Sleep(80);
                            else
                                try { proc.Kill(); } catch { }
                            try { proc.CancelOutputRead(); } catch { }
                            try { proc.CancelErrorRead(); } catch { }

                            string stdout, stderr;
                            lock (bufGate)
                            {
                                stdout = outBuf.ToString();
                                stderr = errBuf.ToString();
                            }

                            if (exited && proc.ExitCode == 0)
                                ok = true;
                            else
                                errText = SwitcherController.FormatInlineError(!string.IsNullOrWhiteSpace(stderr) ? stderr : stdout);
                        }
                    }
                }
                catch (Exception ex)
                {
                    errText = ex.Message;
                }

                if (!IsDisposed && IsHandleCreated)
                {
                    try
                    {
                        BeginInvoke((Action)delegate
                        {
                            _applyingWallpaper = false;
                            _caretTimer.Interval = 500;
                            if (ok)
                            {
                                if (_wallpaperController != null)
                                    _wallpaperController.MarkActive(resetDefault ? null : entry.FullPath);
                                _cornerStatusIsError = false;
                                _cornerStatusText = resetDefault
                                    ? "Default wallpaper restored"
                                    : ("Wallpaper aplicado: " + entry.DisplayName);
                                _cornerNoticeTicks = 5;
                                try { Activate(); SetForegroundWindow(Handle); } catch { }
                            }
                            else
                            {
                                _cornerStatusIsError = true;
                                _cornerStatusText = errText ?? "Failed to apply wallpaper.";
                                _cornerNoticeTicks = 8;
                            }
                            Invalidate();
                        });
                    }
                    catch { }
                }
            });
        }

        private void ToggleVariantMode()
        {
            _lightVariant = !_lightVariant;
            _cornerStatusIsError = false;
            _cornerStatusText = _lightVariant
                ? "Light Mode (Dawn) enabled — press Enter to apply"
                : "Dark Mode enabled — press Enter to apply";
            _cornerNoticeTicks = 6;
            Invalidate();
        }

        private void HandleOutcome(SwitcherOutcome outcome)
        {
            if (outcome == null)
                return;

            if (outcome.Kind == SwitcherOutcomeKind.Close)
            {
                CloseSafely();
                return;
            }

            if (outcome.Kind == SwitcherOutcomeKind.SelectionChanged)
            {
                EnsureRowVisible(_controller.SelectedIndex);
                PalettePreset sel = _controller.SelectedPreset;
                if (sel != null)
                {
                    if (_focus.Marker == "borders" && (!sel.IsActive || _borderClient.IsDirty))
                        _borderClient.RequestPreview(sel);
                    EnsureSelectedThumbnailAsync(sel);
                }
                Invalidate();
                return;
            }

            if (outcome.Kind == SwitcherOutcomeKind.ApplyRequested && outcome.Preset != null)
            {
                StartApplyAsync(outcome.Preset);
            }
        }

        private void ToggleCornersAsync()
        {
            if (_applyingCorners || _controller.Mode == SwitcherMode.Applying)
                return;

            bool previousSquare = _squareCorners;
            bool nextSquare = !previousSquare;
            string targetStyle = nextSquare ? "square" : "rounded";

            _squareCorners = nextSquare;
            _applyingCorners = true;
            _cornerStatusIsError = false;
            _cornerNoticeTicks = 0;
            _cornerStatusText = nextSquare ? "Applying square corners..." : "Applying rounded corners...";
            _caretTimer.Interval = 60;
            ApplyRoundedRegion();
            Invalidate();

            ThreadPool.QueueUserWorkItem(delegate
            {
                string errorText = null;
                bool ok = false;
                try
                {
                    string scriptPath = Path.Combine(_repoRoot, "scripts", "sync_corners.py");
                    string pyExe = FindPythonExe();
                    StringBuilder sb = new StringBuilder();
                    sb.Append("\"");
                    sb.Append(scriptPath);
                    sb.Append("\" --root \"");
                    sb.Append(_repoRoot);
                    sb.Append("\" ");
                    if (_options.DryRun)
                        sb.Append("--diff");
                    else
                        sb.Append("--set " + targetStyle + " --apply");

                    ProcessStartInfo psi = new ProcessStartInfo
                    {
                        FileName = pyExe,
                        Arguments = sb.ToString(),
                        UseShellExecute = false,
                        RedirectStandardOutput = true,
                        RedirectStandardError = true,
                        StandardOutputEncoding = Encoding.UTF8,
                        StandardErrorEncoding = Encoding.UTF8,
                        CreateNoWindow = true
                    };

                    using (Process proc = Process.Start(psi))
                    {
                        if (proc == null)
                        {
                            errorText = "Nao foi possivel iniciar Python.";
                        }
                        else
                        {
                            StringBuilder outBuf = new StringBuilder();
                            StringBuilder errBuf = new StringBuilder();
                            object bufGate = new object();
                            proc.OutputDataReceived += delegate(object s, DataReceivedEventArgs ev)
                            {
                                if (ev.Data != null) { lock (bufGate) { outBuf.AppendLine(ev.Data); } }
                            };
                            proc.ErrorDataReceived += delegate(object s, DataReceivedEventArgs ev)
                            {
                                if (ev.Data != null) { lock (bufGate) { errBuf.AppendLine(ev.Data); } }
                            };
                            proc.BeginOutputReadLine();
                            proc.BeginErrorReadLine();

                            bool exited = proc.WaitForExit(20000);
                            if (exited)
                                Thread.Sleep(80);
                            else
                                try { proc.Kill(); } catch { }
                            try { proc.CancelOutputRead(); } catch { }
                            try { proc.CancelErrorRead(); } catch { }

                            string stdout, stderr;
                            lock (bufGate)
                            {
                                stdout = outBuf.ToString();
                                stderr = errBuf.ToString();
                            }

                            if (!exited)
                            {
                                errorText = "Timed out switching corners (20s).";
                                _log("Corner toggle timeout (" + targetStyle + ")");
                            }
                            else if (proc.ExitCode == 0)
                            {
                                ok = true;
                            }
                            else
                            {
                                string msg = !string.IsNullOrWhiteSpace(stderr) ? stderr.Trim() : stdout.Trim();
                                if (string.IsNullOrWhiteSpace(msg))
                                    msg = "sync_corners.py falhou (exit " + proc.ExitCode + ").";
                                errorText = SwitcherController.FormatInlineError(msg);
                                _log("Corner toggle failed (" + targetStyle + ", exit " + proc.ExitCode + "): " + msg);
                            }
                        }
                    }
                }
                catch (Exception ex)
                {
                    errorText = ex.Message;
                    _log("Corner toggle exception (" + targetStyle + "): " + ex);
                }

                if (!IsDisposed && IsHandleCreated)
                {
                    try
                    {
                        BeginInvoke((Action)delegate
                        {
                            _applyingCorners = false;
                            _caretTimer.Interval = 500;
                            if (ok)
                            {
                                _cornerStatusIsError = false;
                                _cornerStatusText = nextSquare ? "Bordas quadradas aplicadas" : "Bordas arredondadas aplicadas";
                                _cornerNoticeTicks = 5;
                                // Re-assert foreground in case GlazeWM reload or Flow restart nudged focus
                                try { Activate(); SetForegroundWindow(Handle); } catch { }
                            }
                            else
                            {
                                _squareCorners = previousSquare;
                                ApplyRoundedRegion();
                                _cornerStatusIsError = true;
                                _cornerStatusText = errorText;
                                _cornerNoticeTicks = 8;
                            }
                            Invalidate();
                        });
                    }
                    catch
                    {
                    }
                }
            });
        }

        private void StartApplyAsync(PalettePreset preset)
        {
            _borderClient.CancelPending();
            _controller.BeginApply(preset);
            int originX = Left + Width / 2;
            int originY = Top + Height / 2;
            bool hideDuringApply = !_options.DryRun;
            if (hideDuringApply)
            {
                // Hide modal immediately before switch_palette.ps1 captures the screen so
                // the switcher window is never baked into the frozen GPU transition frame.
                _hiddenForApply = true;
                _fadeTimer.Stop();
                Opacity = 0.0;
                Hide();
            }
            else
            {
                _caretTimer.Interval = 60;
                Invalidate();
            }

            ThreadPool.QueueUserWorkItem(delegate
            {
                string errorText = null;
                bool ok = false;
                try
                {
                    string scriptPath = Path.Combine(_repoRoot, "scripts", "switch_palette.ps1");
                    string shellExe = FindPowerShellExe();
                    StringBuilder sb = new StringBuilder();
                    sb.Append("-NoProfile -ExecutionPolicy Bypass -File \"");
                    sb.Append(scriptPath);
                    sb.Append("\" -Preset \"");
                    sb.Append(preset.Id);
                    sb.Append("\" -Variant \"");
                    sb.Append(_lightVariant ? "light" : "dark");
                    sb.Append("\" -RepoRoot \"");
                    sb.Append(_repoRoot);
                    sb.Append("\" -OriginXY \"");
                    sb.Append(originX);
                    sb.Append(",");
                    sb.Append(originY);
                    sb.Append("\"");
                    if (_options.DryRun) sb.Append(" -DryRun");
                    if (_options.SkipWallpaper) sb.Append(" -SkipWallpaper");
                    if (_options.SkipFlowRestart) sb.Append(" -SkipFlowRestart");

                    ProcessStartInfo psi = new ProcessStartInfo
                    {
                        FileName = shellExe,
                        Arguments = sb.ToString(),
                        UseShellExecute = false,
                        RedirectStandardOutput = true,
                        RedirectStandardError = true,
                        StandardOutputEncoding = Encoding.UTF8,
                        StandardErrorEncoding = Encoding.UTF8,
                        CreateNoWindow = true
                    };

                    using (Process proc = Process.Start(psi))
                    {
                        if (proc == null)
                        {
                            errorText = "Nao foi possivel iniciar PowerShell.";
                        }
                        else
                        {
                            StringBuilder outBuf = new StringBuilder();
                            StringBuilder errBuf = new StringBuilder();
                            object bufGate = new object();
                            proc.OutputDataReceived += delegate(object s, DataReceivedEventArgs ev)
                            {
                                if (ev.Data != null)
                                {
                                    lock (bufGate) { outBuf.AppendLine(ev.Data); }
                                }
                            };
                            proc.ErrorDataReceived += delegate(object s, DataReceivedEventArgs ev)
                            {
                                if (ev.Data != null)
                                {
                                    lock (bufGate) { errBuf.AppendLine(ev.Data); }
                                }
                            };
                            proc.BeginOutputReadLine();
                            proc.BeginErrorReadLine();

                            // Wait on the PowerShell process itself (bounded timeout), never on EOF of
                            // redirected pipes which can stay open if a detached daemon inherits handles.
                            bool exited = proc.WaitForExit(60000);
                            if (exited)
                            {
                                Thread.Sleep(30);
                            }
                            else
                            {
                                try { proc.Kill(); } catch { }
                            }
                            try { proc.CancelOutputRead(); } catch { }
                            try { proc.CancelErrorRead(); } catch { }

                            string stdout, stderr;
                            lock (bufGate)
                            {
                                stdout = outBuf.ToString();
                                stderr = errBuf.ToString();
                            }

                            if (!exited)
                            {
                                errorText = "Timed out applying palette (60s).";
                                _log("Apply timeout (" + preset.Id + ")");
                            }
                            else if (proc.ExitCode == 0)
                            {
                                ok = true;
                            }
                            else
                            {
                                string msg = !string.IsNullOrWhiteSpace(stderr) ? stderr.Trim() : stdout.Trim();
                                if (string.IsNullOrWhiteSpace(msg))
                                    msg = "switch_palette.ps1 falhou (exit " + proc.ExitCode + ").";
                                errorText = SwitcherController.FormatInlineError(msg);
                                _log("Apply failed (" + preset.Id + ", exit " + proc.ExitCode + "): " + msg);
                            }
                        }
                    }
                }
                catch (Exception ex)
                {
                    errorText = ex.Message;
                    _log("Apply exception (" + preset.Id + "): " + ex);
                }

                if (!IsDisposed && IsHandleCreated)
                {
                    try
                    {
                        BeginInvoke((Action)delegate
                        {
                            _caretTimer.Interval = 500;
                            if (ok)
                            {
                                _borderClient.MarkConfirmed();
                                _controller.CompleteApplySuccess();
                                CloseImmediately();
                            }
                            else
                            {
                                _controller.CompleteApplyFailure(errorText);
                                if (_hiddenForApply)
                                {
                                    _hiddenForApply = false;
                                    Show();
                                    Opacity = 0.96;
                                    try { Activate(); SetForegroundWindow(Handle); } catch { }
                                }
                                Invalidate();
                            }
                        });
                    }
                    catch
                    {
                    }
                }
            });
        }

        private void EnsureSelectedThumbnailAsync(PalettePreset preset)
        {
            if (preset == null || preset.Wallpaper == null
                || (!preset.Wallpaper.HasBinding && string.IsNullOrWhiteSpace(preset.Wallpaper.Preview)))
                return;

            WallpaperBinding binding = preset.Wallpaper;
            RequestThumbnail(preset.Id, () => WallpaperPreviewResolver.ResolvePreviewPath(binding, _workshopDir, _weConfigPath));
        }

        private void RequestThumbnail(string cacheKey, Func<string> resolvePath)
        {
            lock (_thumbnailRequested)
            {
                if (!_thumbnailRequested.Add(cacheKey))
                    return;
            }

            ThreadPool.QueueUserWorkItem(delegate
            {
                Bitmap thumb;
                try
                {
                    thumb = WallpaperThumbnail.Load(resolvePath(), S(420), S(236));
                }
                catch { return; }

                if (thumb == null) return;
                if (_closing || IsDisposed || !IsHandleCreated)
                {
                    thumb.Dispose();
                    return;
                }
                try
                {
                    BeginInvoke((Action)delegate
                    {
                        if (_closing || IsDisposed)
                        {
                            thumb.Dispose();
                            return;
                        }
                        Bitmap old;
                        if (_thumbnailCache.TryGetValue(cacheKey, out old) && old != null)
                            old.Dispose();
                        _thumbnailCache[cacheKey] = thumb;
                        Invalidate();
                    });
                }
                catch { thumb.Dispose(); }
            });
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;

            PalettePreset theme = _controller.VisualThemePreset ?? new PalettePreset();
            if (InMenu && _activeLight) theme = theme.Dawn ?? theme;
            Rectangle bounds = new Rectangle(0, 0, ClientSize.Width, ClientSize.Height);

            using (SolidBrush bgBrush = new SolidBrush(theme.Background))
            {
                g.FillRectangle(bgBrush, bounds);
            }

            if (InMenu) DrawSettings(g, theme);
            else
            {
                DrawSearchBar(g, theme);
                DrawPresetList(g, theme);
                DrawPreviewPane(g, theme);
            }
            DrawFooter(g, theme);

            // Outer gradient border (Rose -> Iris) matching tacky-borders aesthetic
            float borderRadius = _squareCorners ? 0f : (_usingDwmRoundCorners ? S(8) : S(16));
            RectangleF borderRect = new RectangleF(1f, 1f, ClientSize.Width - 2.5f, ClientSize.Height - 2.5f);
            using (GraphicsPath borderPath = CreateRoundedRect(borderRect, borderRadius))
            using (LinearGradientBrush grad = new LinearGradientBrush(borderRect, theme.Rose, theme.Iris, 45f))
            using (Pen borderPen = new Pen(grad, Math.Max(1.6f, 2f * _scale)))
            {
                g.DrawPath(borderPen, borderPath);
            }
        }

        private void DrawSearchBar(Graphics g, PalettePreset t)
        {
            using (SolidBrush barBg = new SolidBrush(t.Surface))
            {
                g.FillRectangle(barBg, _searchRect);
            }

            // Divider line
            using (Pen divPen = new Pen(Color.FromArgb(140, t.Overlay), 1f))
            {
                g.DrawLine(divPen, _searchRect.Left, _searchRect.Bottom - 1, _searchRect.Right, _searchRect.Bottom - 1);
            }

            // Magnifying glass vector icon
            int iconX = _searchRect.Left + S(20);
            int iconY = _searchRect.Top + (_searchRect.Height / 2);
            int r = S(6);
            using (Pen iconPen = new Pen(t.Rose, Math.Max(1.6f, 1.8f * _scale)) { StartCap = LineCap.Round, EndCap = LineCap.Round })
            {
                g.DrawEllipse(iconPen, iconX - r, iconY - r, r * 2, r * 2);
                g.DrawLine(iconPen, iconX + r - S(1), iconY + r - S(1), iconX + r + S(4), iconY + r + S(4));
            }

            // Query text or placeholder
            string activeQuery = _wallpaperMode && _wallpaperController != null ? _wallpaperController.Query : _controller.Query;
            bool hasQuery = !string.IsNullOrEmpty(activeQuery);
            string placeholder = _menu.Page == SettingsPage.Extract ? "Paleta dinâmica..." :
                _wallpaperMode ? "Pesquisar wallpaper..." : "Pesquisar paleta...";
            string display = hasQuery ? activeQuery : placeholder;
            Color textColor = hasQuery ? t.Text : t.Muted;
            Font searchFont = hasQuery ? _fontSearch : _fontSearchPlaceholder;

            int textStartX = _searchRect.Left + S(44);
            // Offset placeholder slightly right so blinking caret at textStartX never overlaps the first italic glyph
            int drawX = hasQuery ? textStartX : textStartX + S(6);
            int textWidth = Math.Max(S(80), _wallpaperToggleRect.Left - S(10) - drawX);
            Rectangle textRect = new Rectangle(drawX, _searchRect.Top, textWidth, _searchRect.Height);
            using (SolidBrush tb = new SolidBrush(textColor))
            using (StringFormat sf = new StringFormat { LineAlignment = StringAlignment.Center, Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
            {
                g.DrawString(display, searchFont, tb, textRect, sf);

                if (_caretVisible && _controller.Mode == SwitcherMode.Browsing && !_applyingCorners && !_applyingWallpaper)
                {
                    float caretX = textStartX;
                    if (hasQuery)
                    {
                        SizeF measured = g.MeasureString(activeQuery, searchFont, textRect.Width, sf);
                        caretX = Math.Min(textRect.Right - S(4), textRect.Left + measured.Width - S(2));
                    }
                    using (Pen caretPen = new Pen(t.Rose, Math.Max(1.5f, 2f * _scale)))
                    {
                        g.DrawLine(caretPen, caretX, _searchRect.Top + S(14), caretX, _searchRect.Bottom - S(14));
                    }
                }
            }

            // Interactive Wallpaper Picker pill (clickable + Ctrl+W)
            Color wpBg = (_hoveredWallpaperToggle || _wallpaperMode)
                ? Color.FromArgb(_hoveredWallpaperToggle ? 48 : 34, t.Foam)
                : t.Overlay;
            Color wpBorder = (_hoveredWallpaperToggle || _wallpaperMode)
                ? Color.FromArgb(_hoveredWallpaperToggle ? 220 : 160, t.Foam)
                : Color.FromArgb(90, t.Muted);
            using (GraphicsPath wpPath = CreateRoundedRect(_wallpaperToggleRect, S(8)))
            using (SolidBrush wpBrush = new SolidBrush(wpBg))
            using (Pen wpPen = new Pen(wpBorder, 1f))
            {
                g.FillPath(wpBrush, wpPath);
                g.DrawPath(wpPen, wpPath);
            }
            Rectangle wpLblRect = new Rectangle(_wallpaperToggleRect.Left + S(8), _wallpaperToggleRect.Top, _wallpaperToggleRect.Width - S(30), _wallpaperToggleRect.Height);
            using (SolidBrush wpLblBrush = new SolidBrush((_hoveredWallpaperToggle || _wallpaperMode) ? t.Text : t.Subtle))
            using (StringFormat wpsf = new StringFormat { Alignment = StringAlignment.Near, LineAlignment = StringAlignment.Center, FormatFlags = StringFormatFlags.NoWrap })
            {
                g.DrawString("Walls", _fontBadge, wpLblBrush, wpLblRect, wpsf);
            }
            Rectangle wpKeyRect = new Rectangle(_wallpaperToggleRect.Right - S(26), _wallpaperToggleRect.Top, S(20), _wallpaperToggleRect.Height);
            using (SolidBrush wpKeyBrush = new SolidBrush((_hoveredWallpaperToggle || _wallpaperMode) ? t.Foam : t.Muted))
            using (StringFormat wpksf = new StringFormat { Alignment = StringAlignment.Far, LineAlignment = StringAlignment.Center, FormatFlags = StringFormatFlags.NoWrap })
            {
                g.DrawString("^W", _fontPill, wpKeyBrush, wpKeyRect, wpksf);
            }

            // Interactive Dark/Light variant toggle pill (clickable + Ctrl+L)
            Color varBg = (_hoveredVariantToggle || _lightVariant)
                ? Color.FromArgb(_hoveredVariantToggle ? 46 : 30, t.Gold)
                : t.Overlay;
            Color varBorder = (_hoveredVariantToggle || _lightVariant)
                ? Color.FromArgb(_hoveredVariantToggle ? 220 : 150, t.Gold)
                : Color.FromArgb(90, t.Muted);
            using (GraphicsPath vp = CreateRoundedRect(_variantToggleRect, S(8)))
            using (SolidBrush vbBg = new SolidBrush(varBg))
            using (Pen vPen = new Pen(varBorder, 1f))
            {
                g.FillPath(vbBg, vp);
                g.DrawPath(vPen, vp);
            }

            int vIconSize = S(9);
            RectangleF vIconRect = new RectangleF(
                _variantToggleRect.Left + S(9),
                _variantToggleRect.Top + (_variantToggleRect.Height - vIconSize) * 0.5f,
                vIconSize,
                vIconSize);
            using (Pen vIconPen = new Pen(_lightVariant ? t.Gold : t.Iris, Math.Max(1.4f, 1.5f * _scale)))
            using (SolidBrush vIconFill = new SolidBrush(_lightVariant ? t.Gold : t.Iris))
            {
                if (_lightVariant)
                    g.FillEllipse(vIconFill, vIconRect);
                else
                    g.DrawEllipse(vIconPen, vIconRect);
            }

            string varLabel = _lightVariant ? "Light" : "Dark";
            Rectangle vLblRect = new Rectangle(
                _variantToggleRect.Left + S(23),
                _variantToggleRect.Top,
                _variantToggleRect.Width - S(46),
                _variantToggleRect.Height);
            using (SolidBrush vLblBrush = new SolidBrush((_hoveredVariantToggle || _lightVariant) ? t.Text : t.Subtle))
            using (StringFormat vsf = new StringFormat { Alignment = StringAlignment.Near, LineAlignment = StringAlignment.Center, FormatFlags = StringFormatFlags.NoWrap })
            {
                g.DrawString(varLabel, _fontBadge, vLblBrush, vLblRect, vsf);
            }

            Rectangle vKeyRect = new Rectangle(
                _variantToggleRect.Right - S(26),
                _variantToggleRect.Top,
                S(20),
                _variantToggleRect.Height);
            using (SolidBrush vKeyBrush = new SolidBrush(_hoveredVariantToggle ? t.Gold : t.Muted))
            using (StringFormat vksf = new StringFormat { Alignment = StringAlignment.Far, LineAlignment = StringAlignment.Center, FormatFlags = StringFormatFlags.NoWrap })
            {
                g.DrawString("^L", _fontPill, vKeyBrush, vKeyRect, vksf);
            }

            // Interactive corner-style toggle pill (clickable + Ctrl+B)
            Color toggleBg = (_hoveredCornerToggle || _applyingCorners)
                ? Color.FromArgb(42, t.Rose)
                : t.Overlay;
            Color toggleBorder = (_hoveredCornerToggle || _applyingCorners || _squareCorners)
                ? Color.FromArgb(_hoveredCornerToggle ? 210 : 130, t.Rose)
                : Color.FromArgb(90, t.Muted);
            using (GraphicsPath tp = CreateRoundedRect(_cornerToggleRect, S(8)))
            using (SolidBrush tbBg = new SolidBrush(toggleBg))
            using (Pen tPen = new Pen(toggleBorder, 1f))
            {
                g.FillPath(tbBg, tp);
                g.DrawPath(tPen, tp);
            }

            int sqSize = S(10);
            RectangleF sqRect = new RectangleF(
                _cornerToggleRect.Left + S(10),
                _cornerToggleRect.Top + (_cornerToggleRect.Height - sqSize) * 0.5f,
                sqSize,
                sqSize);
            using (GraphicsPath iconPath = CreateRoundedRect(sqRect, _squareCorners ? 0f : S(3)))
            using (Pen iconPen = new Pen(t.Rose, Math.Max(1.4f, 1.5f * _scale)))
            {
                g.DrawPath(iconPen, iconPath);
            }

            string cornerLabel = _squareCorners ? "Square" : "Rounded";
            Rectangle labelRect = new Rectangle(
                _cornerToggleRect.Left + S(25),
                _cornerToggleRect.Top,
                _cornerToggleRect.Width - S(52),
                _cornerToggleRect.Height);
            using (SolidBrush lblBrush = new SolidBrush((_hoveredCornerToggle || _squareCorners) ? t.Text : t.Subtle))
            using (StringFormat lsf = new StringFormat { Alignment = StringAlignment.Near, LineAlignment = StringAlignment.Center, FormatFlags = StringFormatFlags.NoWrap })
            {
                g.DrawString(cornerLabel, _fontBadge, lblBrush, labelRect, lsf);
            }

            Rectangle keyRect = new Rectangle(
                _cornerToggleRect.Right - S(28),
                _cornerToggleRect.Top,
                S(22),
                _cornerToggleRect.Height);
            using (SolidBrush keyBrush = new SolidBrush(_hoveredCornerToggle ? t.Rose : t.Muted))
            using (StringFormat ksf = new StringFormat { Alignment = StringAlignment.Far, LineAlignment = StringAlignment.Center, FormatFlags = StringFormatFlags.NoWrap })
            {
                g.DrawString("^B", _fontPill, keyBrush, keyRect, ksf);
            }

            // Count badge pill
            int shown = _wallpaperMode && _wallpaperController != null ? _wallpaperController.FilteredEntries.Count : _controller.FilteredPresets.Count;
            int total = _wallpaperMode && _wallpaperController != null ? _wallpaperController.AllEntries.Count : _controller.AllPresets.Count;
            string unitSingular = _wallpaperMode ? "wall" : "theme";
            string unitPlural = _wallpaperMode ? "walls" : "themes";
            string badge = shown == total
                ? string.Format("{0} {1}", total, total == 1 ? unitSingular : unitPlural)
                : string.Format("{0}/{1}", shown, total);

            Rectangle badgeRect = new Rectangle(_searchRect.Right - S(96), _searchRect.Top + S(13), S(78), S(24));
            using (GraphicsPath bp = CreateRoundedRect(badgeRect, S(8)))
            using (SolidBrush bb = new SolidBrush(t.Overlay))
            using (SolidBrush bt = new SolidBrush(t.Subtle))
            using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
            {
                g.FillPath(bb, bp);
                g.DrawString(badge, _fontBadge, bt, badgeRect, sf);
            }
        }

        private void DrawPresetList(Graphics g, PalettePreset t)
        {
            // Right divider between list and preview pane
            using (Pen divPen = new Pen(Color.FromArgb(120, t.Overlay), 1f))
            {
                g.DrawLine(divPen, _listRect.Right, _listRect.Top, _listRect.Right, _listRect.Bottom);
            }

            GraphicsState clipState = g.Save();
            g.SetClip(_listRect);
            try
            {
                if (_wallpaperMode && _wallpaperController != null)
                {
                    DrawWallpaperList(g, t);
                    return;
                }

                IList<PalettePreset> items = _controller.FilteredPresets;
                if (items.Count == 0)
                {
                    using (SolidBrush eb = new SolidBrush(t.Muted))
                    using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                    {
                        g.DrawString("No matching palette found", _fontEmpty, eb, _listRect, sf);
                    }
                    return;
                }

                int rowH = S(58);
                int rowGap = S(8);
                int pad = S(12);

                for (int i = 0; i < items.Count; i++)
                {
                    int y = _listRect.Top + pad + i * (rowH + rowGap) - _scrollOffset;
                    if (y + rowH < _listRect.Top || y > _listRect.Bottom)
                        continue;

                    Rectangle row = new Rectangle(_listRect.Left + pad, y, _listRect.Width - pad * 2, rowH);
                    DrawPresetRow(g, items[i], row, i == _controller.SelectedIndex, i == _hoveredIndex, t);
                }
            }
            finally
            {
                g.Restore(clipState);
            }
        }

        private void DrawPresetRow(Graphics g, PalettePreset item, Rectangle row, bool selected, bool hovered, PalettePreset t)
        {
            Color fill = selected ? t.Overlay : (hovered ? Color.FromArgb(140, t.Overlay) : t.Surface);
            using (GraphicsPath rp = CreateRoundedRect(row, S(10)))
            using (SolidBrush fb = new SolidBrush(fill))
            {
                g.FillPath(fb, rp);
                if (selected)
                {
                    using (Pen bp = new Pen(Color.FromArgb(180, item.Rose), 1.2f))
                    {
                        g.DrawPath(bp, rp);
                    }
                }
            }

            // Left accent bar on selected row
            if (selected)
            {
                Rectangle bar = new Rectangle(row.Left + S(4), row.Top + S(10), S(3), row.Height - S(20));
                using (GraphicsPath barP = CreateRoundedRect(bar, S(2)))
                using (SolidBrush barB = new SolidBrush(item.Rose))
                {
                    g.FillPath(barB, barP);
                }
            }

            // Preset display name
            int textX = row.Left + S(16);
            int nameMaxW = row.Width - S(88);
            Font nameFont = selected ? _fontRowBold : _fontRowRegular;
            using (SolidBrush nb = new SolidBrush(selected ? t.Text : t.Subtle))
            using (StringFormat sf = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
            {
                g.DrawString(item.Name, nameFont, nb, new RectangleF(textX, row.Top + S(8), nameMaxW, S(20)), sf);
            }

            // Active pill
            if (item.IsActive)
            {
                Rectangle pill = new Rectangle(row.Right - S(66), row.Top + S(7), S(56), S(20));
                using (GraphicsPath pp = CreateRoundedRect(pill, S(6)))
                using (SolidBrush pb = new SolidBrush(Color.FromArgb(46, item.Pine)))
                using (SolidBrush pt = new SolidBrush(item.Pine))
                using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                {
                    g.FillPath(pb, pp);
                    g.DrawString("\u25cf ativo", _fontPill, pt, pill, sf);
                }
            }

            // Swatch row: bg chip + 6 accent chips
            int swSize = S(13);
            int swGap = S(5);
            int swY = row.Bottom - S(21);

            Rectangle bgChip = new Rectangle(textX, swY, S(18), swSize);
            using (GraphicsPath cp = CreateRoundedRect(bgChip, S(4)))
            using (SolidBrush cb = new SolidBrush(item.Background))
            using (Pen cpen = new Pen(Color.FromArgb(120, item.Text), 1f))
            {
                g.FillPath(cb, cp);
                g.DrawPath(cpen, cp);
            }

            Color[] accents = item.AccentSwatches();
            int curX = bgChip.Right + S(8);
            for (int i = 0; i < accents.Length; i++)
            {
                Rectangle chip = new Rectangle(curX, swY, swSize, swSize);
                using (GraphicsPath cp = CreateRoundedRect(chip, S(4)))
                using (SolidBrush cb = new SolidBrush(accents[i]))
                {
                    g.FillPath(cb, cp);
                }
                curX += swSize + swGap;
            }
        }

        private void DrawWallpaperList(Graphics g, PalettePreset t)
        {
            IList<WallpaperEntry> items = _wallpaperController.FilteredEntries;
            if (items.Count == 0)
            {
                using (SolidBrush eb = new SolidBrush(t.Muted))
                using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                {
                    g.DrawString("No wallpapers found in ~/Pictures/wallpapers", _fontEmpty, eb, _listRect, sf);
                }
                return;
            }

            int rowH = S(58);
            int rowGap = S(8);
            int pad = S(12);
            for (int i = 0; i < items.Count; i++)
            {
                int y = _listRect.Top + pad + i * (rowH + rowGap) - _scrollOffset;
                if (y + rowH < _listRect.Top || y > _listRect.Bottom)
                    continue;
                Rectangle row = new Rectangle(_listRect.Left + pad, y, _listRect.Width - pad * 2, rowH);
                bool selected = i == _wallpaperController.SelectedIndex;
                bool hovered = i == _hoveredIndex;
                WallpaperEntry item = items[i];

                Color fill = selected ? t.Overlay : (hovered ? Color.FromArgb(140, t.Overlay) : t.Surface);
                using (GraphicsPath rp = CreateRoundedRect(row, S(10)))
                using (SolidBrush fb = new SolidBrush(fill))
                {
                    g.FillPath(fb, rp);
                    if (selected)
                    {
                        using (Pen bp = new Pen(Color.FromArgb(180, t.Foam), 1.2f))
                            g.DrawPath(bp, rp);
                    }
                }
                if (selected)
                {
                    Rectangle bar = new Rectangle(row.Left + S(4), row.Top + S(10), S(3), row.Height - S(20));
                    using (GraphicsPath barP = CreateRoundedRect(bar, S(2)))
                    using (SolidBrush barB = new SolidBrush(t.Foam))
                        g.FillPath(barB, barP);
                }
                int textX = row.Left + S(16);
                int nameMaxW = row.Width - S(86);
                using (SolidBrush nb = new SolidBrush(selected ? t.Text : t.Subtle))
                using (StringFormat sf = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                    g.DrawString(item.DisplayName, selected ? _fontRowBold : _fontRowRegular, nb, new RectangleF(textX, row.Top + S(9), nameMaxW, S(20)), sf);

                if (item.IsActive)
                {
                    Rectangle pill = new Rectangle(row.Right - S(66), row.Top + S(8), S(56), S(20));
                    using (GraphicsPath pp = CreateRoundedRect(pill, S(6)))
                    using (SolidBrush pb = new SolidBrush(Color.FromArgb(46, t.Pine)))
                    using (SolidBrush pt = new SolidBrush(t.Pine))
                    using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                    {
                        g.FillPath(pb, pp);
                        g.DrawString("\u25cf ativo", _fontPill, pt, pill, sf);
                    }
                }

                string sub = string.Format("{0}  \u00b7  {1} KB", item.Extension, item.SizeKb);
                using (SolidBrush sb = new SolidBrush(t.Muted))
                using (StringFormat sf = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                    g.DrawString(sub, _fontMeta, sb, new RectangleF(textX, row.Bottom - S(22), row.Width - S(28), S(16)), sf);
            }
        }

        private void DrawPreviewPane(Graphics g, PalettePreset t)
        {
            if (_wallpaperMode && _wallpaperController != null)
            {
                DrawWallpaperPreviewPane(g, t);
                return;
            }

            PalettePreset sel = _controller.SelectedPreset;
            if (sel == null)
            {
                using (SolidBrush b = new SolidBrush(t.Muted))
                using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                {
                    g.DrawString("Select a palette to preview", _fontMeta, b, _previewRect, sf);
                }
                return;
            }

            int pad = S(16);
            int innerW = _previewRect.Width - pad * 2;
            int thumbH = (int)(innerW * 9.0 / 16.0);
            int maxThumbH = _previewRect.Height - S(148);
            if (thumbH > maxThumbH)
                thumbH = Math.Max(S(110), maxThumbH);

            Rectangle frame = new Rectangle(_previewRect.Left + pad, _previewRect.Top + pad, innerW, thumbH);

            Bitmap thumb;
            bool hasThumb = _thumbnailCache.TryGetValue(sel.Id, out thumb) && thumb != null;

            using (GraphicsPath framePath = CreateRoundedRect(frame, S(12)))
            {
                GraphicsState frameClip = g.Save();
                g.SetClip(framePath);
                if (hasThumb)
                {
                    g.DrawImage(thumb, frame);
                }
                else
                {
                    DrawMiniDesktopMockup(g, frame, sel);
                }
                g.Restore(frameClip);

                using (Pen borderPen = new Pen(Color.FromArgb(160, sel.Overlay), 1.2f))
                {
                    g.DrawPath(borderPen, framePath);
                }
            }

            // Metadata block below preview frame
            int metaY = frame.Bottom + S(14);
            using (SolidBrush tb = new SolidBrush(t.Text))
            using (StringFormat sf = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
            {
                g.DrawString(sel.Name, _fontTitle, tb, new RectangleF(frame.Left, metaY, frame.Width, S(24)), sf);
            }

            if (!string.IsNullOrEmpty(sel.Description))
            {
                using (SolidBrush db = new SolidBrush(t.Subtle))
                using (StringFormat sf = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                {
                    g.DrawString(sel.Description, _fontMeta, db, new RectangleF(frame.Left, metaY + S(24), frame.Width, S(18)), sf);
                }
            }

            // Hex summary line
            string hexSummary = string.Format("bg {0}  \u00b7  surface {1}  \u00b7  accent {2}", sel.BackgroundHex, sel.SurfaceHex, sel.RoseHex);
            using (SolidBrush hb = new SolidBrush(t.Muted))
            using (StringFormat sf = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
            {
                g.DrawString(hexSummary, _fontMeta, hb, new RectangleF(frame.Left, metaY + S(46), frame.Width, S(18)), sf);
            }

            // 8-color full swatch strip
            Color[] strip = { sel.Background, sel.Surface, sel.Love, sel.Gold, sel.Rose, sel.Pine, sel.Foam, sel.Iris };
            int stripY = metaY + S(70);
            int stripH = S(18);
            int gap = S(6);
            int swW = (frame.Width - gap * (strip.Length - 1)) / strip.Length;
            for (int i = 0; i < strip.Length; i++)
            {
                Rectangle r = new Rectangle(frame.Left + i * (swW + gap), stripY, swW, stripH);
                using (GraphicsPath rp = CreateRoundedRect(r, S(5)))
                using (SolidBrush rb = new SolidBrush(strip[i]))
                {
                    g.FillPath(rb, rp);
                    if (i < 2)
                    {
                        using (Pen p = new Pen(Color.FromArgb(100, sel.Muted), 1f))
                            g.DrawPath(p, rp);
                    }
                }
            }

            // Wallpaper binding summary pill
            string wpLabel = sel.Wallpaper != null ? sel.Wallpaper.SummaryLabel() : "Sem wallpaper vinculado";
            Color wpColor = (sel.Wallpaper != null && sel.Wallpaper.HasBinding) ? t.Foam : t.Muted;
            using (SolidBrush wb = new SolidBrush(wpColor))
            using (StringFormat sf = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
            {
                g.DrawString("\u25a3 " + wpLabel, _fontMeta, wb, new RectangleF(frame.Left, stripY + S(26), frame.Width, S(18)), sf);
            }
        }

        private void DrawWallpaperPreviewPane(Graphics g, PalettePreset t)
        {
            WallpaperEntry sel = _wallpaperController.SelectedEntry;
            if (sel == null)
            {
                using (SolidBrush b = new SolidBrush(t.Muted))
                using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                    g.DrawString("Selecione um wallpaper", _fontMeta, b, _previewRect, sf);
                return;
            }

            int pad = S(16);
            int innerW = _previewRect.Width - pad * 2;
            int thumbH = (int)(innerW * 9.0 / 16.0);
            int maxThumbH = _previewRect.Height - S(128);
            if (thumbH > maxThumbH) thumbH = Math.Max(S(110), maxThumbH);
            Rectangle frame = new Rectangle(_previewRect.Left + pad, _previewRect.Top + pad, innerW, thumbH);

            Bitmap thumb;
            bool hasThumb = _thumbnailCache.TryGetValue("wp:" + sel.FullPath, out thumb) && thumb != null;
            using (GraphicsPath framePath = CreateRoundedRect(frame, S(12)))
            {
                GraphicsState frameClip = g.Save();
                g.SetClip(framePath);
                if (hasThumb)
                    g.DrawImage(thumb, frame);
                else
                    using (SolidBrush ph = new SolidBrush(t.Surface))
                        g.FillRectangle(ph, frame);
                g.Restore(frameClip);

                using (Pen borderPen = new Pen(Color.FromArgb(160, t.Foam), 1.2f))
                    g.DrawPath(borderPen, framePath);
            }

            int metaY = frame.Bottom + S(16);
            using (SolidBrush tb = new SolidBrush(t.Text))
            using (StringFormat sf = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                g.DrawString(sel.DisplayName, _fontTitle, tb, new RectangleF(frame.Left, metaY, frame.Width, S(24)), sf);

            using (SolidBrush fb = new SolidBrush(t.Subtle))
            using (StringFormat sf = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                g.DrawString(sel.FileName + "  \u00b7  " + sel.Extension + "  \u00b7  " + sel.SizeKb + " KB", _fontMeta, fb, new RectangleF(frame.Left, metaY + S(26), frame.Width, S(18)), sf);

            using (SolidBrush hb = new SolidBrush(t.Foam))
            using (StringFormat sf = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                g.DrawString(_menu.Page == SettingsPage.Extract ? "Gerar e aplicar paleta OKLCH" : "Wallpaper Engine + Desktop + Tela de bloqueio", _fontMeta, hb, new RectangleF(frame.Left, metaY + S(50), frame.Width, S(18)), sf);
        }

        private void DrawMiniDesktopMockup(Graphics g, Rectangle frame, PalettePreset p, bool? square = null,
            GlazeInactiveDim.FocusOptions focus = null)
        {
            focus = focus ?? _focus;
            // Subtle wallpaper gradient background
            using (LinearGradientBrush bgGrad = new LinearGradientBrush(frame, p.Background, p.Surface, 135f))
            {
                g.FillRectangle(bgGrad, frame);
            }

            int pad = S(10);
            // Mini YASB top bar
            Rectangle bar = new Rectangle(frame.Left + pad, frame.Top + pad, frame.Width - pad * 2, S(16));
            using (GraphicsPath bp = CreateRoundedRect(bar, S(5)))
            using (SolidBrush bb = new SolidBrush(p.Surface))
            {
                g.FillPath(bb, bp);
            }
            // Workspace pills on mini bar
            for (int i = 0; i < 4; i++)
            {
                Rectangle ws = new Rectangle(bar.Left + S(6) + i * S(14), bar.Top + S(4), S(10), S(8));
                using (GraphicsPath wp = CreateRoundedRect(ws, S(3)))
                using (SolidBrush wb = new SolidBrush(i == 0 ? p.Rose : p.Overlay))
                {
                    g.FillPath(wb, wp);
                }
            }
            // Clock dot in center of mini bar
            Rectangle clk = new Rectangle(bar.Left + bar.Width / 2 - S(16), bar.Top + S(5), S(32), S(6));
            using (GraphicsPath cp = CreateRoundedRect(clk, S(3)))
            using (SolidBrush cb = new SolidBrush(p.Subtle))
            {
                g.FillPath(cb, cp);
            }

            // Two tiled windows below mini bar
            int winTop = bar.Bottom + S(8);
            int winH = frame.Bottom - pad - winTop;
            int winW = (frame.Width - pad * 2 - S(8)) / 2;

            Rectangle leftWin = new Rectangle(frame.Left + pad, winTop, winW, winH);
            Rectangle rightWin = new Rectangle(leftWin.Right + S(8), winTop, winW, winH);

            // Focused left window (active tacky-borders gradient or solid mono border)
            using (GraphicsPath lw = CreateRoundedRect(leftWin, S(8), square))
            using (SolidBrush lbg = new SolidBrush(p.Background))
            using (LinearGradientBrush lgrad = new LinearGradientBrush(leftWin, p.BorderActiveStart, p.BorderActiveEnd, 45f))
            using (Pen lpen = new Pen(lgrad, Math.Max(1.8f, 2f * _scale)))
            {
                g.FillPath(lbg, lw);
                if (focus.Marker == "borders") g.DrawPath(lpen, lw);
            }

            // Mock terminal syntax lines inside left window
            Color[] lineColors = { p.Pine, p.Text, p.Foam, p.Gold, p.Iris, p.Rose };
            float[] lineWidths = { 0.45f, 0.78f, 0.62f, 0.50f, 0.70f, 0.35f };
            for (int i = 0; i < lineColors.Length; i++)
            {
                int ly = leftWin.Top + S(12) + i * S(13);
                if (ly + S(5) > leftWin.Bottom - S(8)) break;
                int lwPx = (int)((leftWin.Width - S(20)) * lineWidths[i]);
                Rectangle ln = new Rectangle(leftWin.Left + S(10), ly, Math.Max(S(16), lwPx), S(5));
                using (GraphicsPath lp = CreateRoundedRect(ln, S(2)))
                using (SolidBrush lb = new SolidBrush(lineColors[i]))
                {
                    g.FillPath(lb, lp);
                }
            }

            // Inactive right window
            using (GraphicsPath rw = CreateRoundedRect(rightWin, S(8), square))
            using (SolidBrush rbg = new SolidBrush(p.Surface))
            using (Pen rpen = new Pen(Color.FromArgb(140, p.BorderInactive), 1.2f))
            {
                g.FillPath(rbg, rw);
                if (focus.Marker == "borders") g.DrawPath(rpen, rw);
            }
            // Mock code blocks in right window
            Color[] rColors = { p.Muted, p.Subtle, p.Love, p.Foam };
            float[] rWidths = { 0.60f, 0.42f, 0.72f, 0.52f };
            for (int i = 0; i < rColors.Length; i++)
            {
                int ly = rightWin.Top + S(14) + i * S(16);
                if (ly + S(5) > rightWin.Bottom - S(8)) break;
                int rwPx = (int)((rightWin.Width - S(20)) * rWidths[i]);
                Rectangle ln = new Rectangle(rightWin.Left + S(10), ly, Math.Max(S(16), rwPx), S(5));
                using (GraphicsPath lp = CreateRoundedRect(ln, S(2)))
                using (SolidBrush lb = new SolidBrush(rColors[i]))
                {
                    g.FillPath(lb, lp);
                }
            }
            DrawFocusSample(g, p, bar, leftWin, rightWin, square, focus);
        }

        private void DrawFooter(Graphics g, PalettePreset t)
        {
            using (SolidBrush fb = new SolidBrush(t.Surface))
            {
                g.FillRectangle(fb, _footerRect);
            }
            using (Pen divPen = new Pen(Color.FromArgb(140, t.Overlay), 1f))
            {
                g.DrawLine(divPen, _footerRect.Left, _footerRect.Top, _footerRect.Right, _footerRect.Top);
            }

            if (_controller.Mode == SwitcherMode.Applying || _applyingCorners || _applyingWallpaper)
            {
                // Animated progress bar along top edge of footer
                int barW = Math.Max(S(80), _footerRect.Width / 3);
                int travel = _footerRect.Width + barW;
                int barX = _footerRect.Left - barW + (int)(travel * _progressPhase);
                Rectangle prog = new Rectangle(barX, _footerRect.Top, barW, S(3));
                using (SolidBrush pb = new SolidBrush(t.Rose))
                {
                    g.FillRectangle(pb, Rectangle.Intersect(prog, _footerRect));
                }

                string statusMsg = (_applyingCorners || _applyingWallpaper) ? (_cornerStatusText ?? "Applying...") : _controller.StatusMessage;
                using (SolidBrush tb = new SolidBrush(t.Rose))
                using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                {
                    g.DrawString(statusMsg, _fontFooterBold, tb, _footerRect, sf);
                }
                return;
            }

            if (_controller.Mode == SwitcherMode.Error)
            {
                string err = _controller.ErrorMessage + "  \u00b7  Enter retry  \u00b7  Esc close";
                Rectangle padRect = new Rectangle(_footerRect.Left + S(14), _footerRect.Top, _footerRect.Width - S(28), _footerRect.Height);
                using (SolidBrush eb = new SolidBrush(t.Love))
                using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Near, LineAlignment = StringAlignment.Center, Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                {
                    g.DrawString(err, _fontFooterBold, eb, padRect, sf);
                }
                return;
            }

            if (!string.IsNullOrEmpty(_cornerStatusText))
            {
                Color statusCol = _cornerStatusIsError ? t.Love : t.Pine;
                Rectangle padRect = new Rectangle(_footerRect.Left + S(14), _footerRect.Top, _footerRect.Width - S(28), _footerRect.Height);
                using (SolidBrush sb = new SolidBrush(statusCol))
                using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center, Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
                {
                    g.DrawString(_cornerStatusText, _fontFooterBold, sb, padRect, sf);
                }
                return;
            }

            string hint = _wallpaperMode
                ? "\u2191\u2193 / ^J^K navigate  \u00b7  Enter apply  \u00b7  ^G extract palette  \u00b7  ^R default  \u00b7  Esc back"
                : "\u2191\u2193 / ^J^K navigate  \u00b7  ^W walls  \u00b7  ^L dark/light  \u00b7  ^B corners  \u00b7  Enter apply";
            if (_menu.Page == SettingsPage.Palettes && _options.Page == SettingsPage.Home && !_wallpaperMode)
                hint = "↑↓  J/K   Navegar    ^W   Wallpapers    ^L   Claro/escuro    ^B   Cantos    Enter   Aplicar    Esc   Voltar";
            if (_menu.Page == SettingsPage.EditPadding)
                hint = "↑↓   Lado     ←→   1 px     Shift + ←→   4 px     Enter   Salvar     Esc   Cancelar";
            else if (_menu.Page == SettingsPage.EditFocus)
                hint = "↑↓   Campo     ←→   Ajustar     Shift + ←→   Passo maior     Enter   Salvar     Esc   Cancelar";
            else if (InMenu) hint = "↑↓  J/K   Navegar     /   Pesquisar     Enter   Selecionar     Esc   " +
                (_menu.Page == _options.Page ? "Fechar" : "Voltar");
            else if (_wallpaperMode && _menu.Page == SettingsPage.Extract)
                hint = "↑↓   Navegar     Enter   Extrair e aplicar paleta     Esc   Voltar";
            using (SolidBrush hb = new SolidBrush(t.Subtle))
            using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
            {
                g.DrawString(hint, _fontFooter, hb, _footerRect, sf);
            }
        }

        private void UpdateLayoutRects()
        {
            int w = ClientSize.Width;
            int h = ClientSize.Height;
            int searchH = S(50);
            int footerH = S(36);
            int bodyTop = searchH;
            int bodyH = Math.Max(100, h - searchH - footerH);
            int listW = (int)(w * 0.44);

            _searchRect = new Rectangle(0, 0, w, searchH);
            int badgeLeft = _searchRect.Right - S(96);
            int toggleW = S(148);
            int variantW = S(98);
            int wallW = S(82);
            _cornerToggleRect = new Rectangle(badgeLeft - S(6) - toggleW, _searchRect.Top + S(13), toggleW, S(24));
            _variantToggleRect = new Rectangle(_cornerToggleRect.Left - S(6) - variantW, _searchRect.Top + S(13), variantW, S(24));
            _wallpaperToggleRect = new Rectangle(_variantToggleRect.Left - S(6) - wallW, _searchRect.Top + S(13), wallW, S(24));
            _listRect = new Rectangle(0, bodyTop, listW, bodyH);
            _previewRect = new Rectangle(listW, bodyTop, w - listW, bodyH);
            _footerRect = new Rectangle(0, h - footerH, w, footerH);
        }

        private void ApplyRoundedRegion()
        {
            if (ClientSize.Width <= 0 || ClientSize.Height <= 0)
                return;

            if (_squareCorners)
            {
                _usingDwmRoundCorners = false;
                try
                {
                    int pref = DWMWCP_DONOTROUND;
                    DwmSetWindowAttribute(Handle, DWMWA_WINDOW_CORNER_PREFERENCE, ref pref, sizeof(int));
                }
                catch
                {
                }
                if (Region != null)
                {
                    Region old = Region;
                    Region = null;
                    old.Dispose();
                }
                return;
            }

            // Prefer native Windows 11 DWM rounded corners (hardware-antialiased + native drop shadow)
            try
            {
                int pref = DWMWCP_ROUND;
                if (DwmSetWindowAttribute(Handle, DWMWA_WINDOW_CORNER_PREFERENCE, ref pref, sizeof(int)) == 0)
                {
                    _usingDwmRoundCorners = true;
                    if (Region != null)
                    {
                        Region old = Region;
                        Region = null;
                        old.Dispose();
                    }
                    return;
                }
            }
            catch
            {
            }

            _usingDwmRoundCorners = false;
            using (GraphicsPath path = CreateRoundedRect(new RectangleF(0, 0, ClientSize.Width, ClientSize.Height), S(16)))
            {
                Region old = Region;
                Region = new Region(path);
                if (old != null)
                    old.Dispose();
            }
        }

        private int HitTestRow(int x, int y)
        {
            if (!_listRect.Contains(x, y))
                return -1;
            int rowH = S(58);
            int rowGap = S(8);
            int pad = S(12);
            int relY = y - _listRect.Top - pad + _scrollOffset;
            if (relY < 0)
                return -1;
            int stride = rowH + rowGap;
            int idx = relY / stride;
            int inRow = relY % stride;
            int count = _wallpaperMode && _wallpaperController != null
                ? _wallpaperController.FilteredEntries.Count
                : _controller.FilteredPresets.Count;
            if (inRow >= rowH || idx < 0 || idx >= count)
                return -1;
            return idx;
        }

        private int ComputeMaxScroll()
        {
            int count = _wallpaperMode && _wallpaperController != null
                ? _wallpaperController.FilteredEntries.Count
                : _controller.FilteredPresets.Count;
            if (count == 0) return 0;
            int pad = S(12);
            int totalH = pad * 2 + count * S(58) + Math.Max(0, count - 1) * S(8);
            return Math.Max(0, totalH - _listRect.Height);
        }

        private void EnsureRowVisible(int index)
        {
            if (index < 0)
            {
                _scrollOffset = 0;
                return;
            }
            int pad = S(12);
            int rowH = S(58);
            int stride = rowH + S(8);
            int rowTop = pad + index * stride;
            int rowBottom = rowTop + rowH + pad;
            if (rowTop - pad < _scrollOffset)
                _scrollOffset = Math.Max(0, rowTop - pad);
            else if (rowBottom > _scrollOffset + _listRect.Height)
                _scrollOffset = Math.Min(ComputeMaxScroll(), rowBottom - _listRect.Height);
        }

        private static string MapKeyData(Keys keyData)
        {
            if (keyData == Keys.Escape) return "Escape";
            if (keyData == Keys.Up) return "Up";
            if (keyData == Keys.Down) return "Down";
            if (keyData == Keys.Tab) return "Tab";
            if (keyData == (Keys.Shift | Keys.Tab)) return "ShiftTab";
            if (keyData == Keys.Enter || keyData == Keys.Return) return "Enter";
            if (keyData == Keys.Back) return "Backspace";
            if (keyData == (Keys.Control | Keys.Back)) return "CtrlBackspace";
            if (keyData == (Keys.Control | Keys.J)) return "CtrlJ";
            if (keyData == (Keys.Control | Keys.K)) return "CtrlK";
            if (keyData == (Keys.Control | Keys.N)) return "Down";
            if (keyData == (Keys.Control | Keys.P)) return "Up";
            return null;
        }

        private static string FindPythonExe()
        {
            string localApp = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            string pyDir = Path.Combine(localApp, "Programs", "Python");
            try
            {
                if (Directory.Exists(pyDir))
                {
                    string[] dirs = Directory.GetDirectories(pyDir, "Python3*");
                    Array.Sort(dirs, StringComparer.OrdinalIgnoreCase);
                    for (int i = dirs.Length - 1; i >= 0; i--)
                    {
                        string cand = Path.Combine(dirs[i], "python.exe");
                        if (File.Exists(cand))
                            return cand;
                    }
                }
            }
            catch
            {
            }
            return "python.exe";
        }

        private static string FindPowerShellExe()
        {
            string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            string scoopPwsh = Path.Combine(home, "scoop", "apps", "pwsh", "current", "pwsh.exe");
            if (File.Exists(scoopPwsh))
                return scoopPwsh;
            string progPwsh = @"C:\Program Files\PowerShell\7\pwsh.exe";
            if (File.Exists(progPwsh))
                return progPwsh;
            return "powershell.exe";
        }

        private static string FirstLine(string text)
        {
            if (string.IsNullOrEmpty(text))
                return string.Empty;
            string[] lines = text.Replace("\r\n", "\n").Split('\n');
            for (int i = 0; i < lines.Length; i++)
            {
                string trimmed = lines[i].Trim();
                if (!string.IsNullOrEmpty(trimmed))
                    return trimmed;
            }
            return text.Trim();
        }

        private static bool IsLightVariantMode()
        {
            try
            {
                string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                string path = Path.Combine(home, ".config", "colors", "palette.local.json");
                if (!File.Exists(path))
                    return false;
                string raw = File.ReadAllText(path);
                return raw.IndexOf("\"light\"", StringComparison.OrdinalIgnoreCase) >= 0;
            }
            catch
            {
                return false;
            }
        }

        private static bool IsSquareCornerMode()
        {
            try
            {
                string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                string path = Path.Combine(home, ".config", "colors", "corners.local.json");
                if (!File.Exists(path))
                    return false;
                string raw = File.ReadAllText(path);
                return raw.IndexOf("\"square\"", StringComparison.OrdinalIgnoreCase) >= 0;
            }
            catch
            {
                return false;
            }
        }

        private GraphicsPath CreateRoundedRect(RectangleF r, float radius, bool? square = null)
        {
            GraphicsPath path = new GraphicsPath();
            if ((square ?? _squareCorners) || radius <= 0.01f)
            {
                path.AddRectangle(r);
                return path;
            }
            float d = Math.Min(radius * 2f, Math.Min(r.Width, r.Height));
            path.AddArc(r.X, r.Y, d, d, 180, 90);
            path.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            path.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            path.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            path.CloseFigure();
            return path;
        }

        private static float ResolveMonitorScale(IntPtr fgHwnd)
        {
            try
            {
                if (fgHwnd != IntPtr.Zero)
                {
                    IntPtr hMon = MonitorFromWindow(fgHwnd, MONITOR_DEFAULTTONEAREST);
                    if (hMon != IntPtr.Zero)
                    {
                        uint dpiX, dpiY;
                        if (GetDpiForMonitor(hMon, MDT_EFFECTIVE_DPI, out dpiX, out dpiY) == 0 && dpiX >= 96)
                            return Math.Max(1.0f, dpiX / 96.0f);
                    }
                }
            }
            catch
            {
            }

            try
            {
                using (Graphics g = Graphics.FromHwnd(IntPtr.Zero))
                {
                    return Math.Max(1.0f, g.DpiX / 96.0f);
                }
            }
            catch
            {
                return 1.0f;
            }
        }

        private static string ResolveFontFamilyName()
        {
            string[] candidates = { "JetBrainsMono Nerd Font", "JetBrains Mono", "Cascadia Mono", "Segoe UI" };
            for (int i = 0; i < candidates.Length; i++)
            {
                try
                {
                    using (Font f = new Font(candidates[i], 10f, FontStyle.Regular, GraphicsUnit.Point))
                    {
                        if (string.Equals(f.Name, candidates[i], StringComparison.OrdinalIgnoreCase))
                            return candidates[i];
                    }
                }
                catch
                {
                }
            }
            return FontFamily.GenericSansSerif.Name;
        }

        private int S(int px)
        {
            return (int)Math.Round(px * _scale);
        }

        private void OnFadeTick(object sender, EventArgs e)
        {
            if (_fadingOut)
            {
                double tOut = Math.Min(1.0, _fadeWatch.Elapsed.TotalMilliseconds / 75.0);
                double easedOut = 1.0 - Math.Pow(1.0 - tOut, 3.0);
                double nextOut = 0.96 * (1.0 - easedOut);
                if (tOut >= 1.0 || nextOut <= 0.02)
                {
                    Opacity = 0.0;
                    _fadeTimer.Stop();
                    CloseImmediately();
                }
                else
                {
                    Opacity = nextOut;
                }
                return;
            }

            double tIn = Math.Min(1.0, _fadeWatch.Elapsed.TotalMilliseconds / 120.0);
            double easedIn = 1.0 - Math.Pow(1.0 - tIn, 3.0);
            double next = 0.96 * easedIn;
            if (tIn >= 1.0 || next >= 0.955)
            {
                Opacity = 0.96;
                _fadeTimer.Stop();
            }
            else
            {
                Opacity = next;
            }
        }

        private void OnPollCloseSignal(object sender, EventArgs e)
        {
            if (_closeSignal != null && _closeSignal.WaitOne(0))
            {
                if (!Busy)
                    CloseSafely();
            }
        }

        private void CloseSafely()
        {
            if (_closing)
                return;
            if (!Visible || Opacity <= 0.05)
            {
                CloseImmediately();
                return;
            }
            _closing = true;
            _fadingOut = true;
            if (_signalTimer != null) _signalTimer.Stop();
            if (_caretTimer != null) _caretTimer.Stop();
            if (_autoCloseTimer != null) _autoCloseTimer.Stop();
            _fadeWatch.Restart();
            if (_fadeTimer != null) _fadeTimer.Start();
        }

        private void CloseImmediately()
        {
            _closing = true;
            _fadingOut = false;
            if (_fadeTimer != null) _fadeTimer.Stop();
            if (_signalTimer != null) _signalTimer.Stop();
            if (_caretTimer != null) _caretTimer.Stop();
            if (_autoCloseTimer != null) _autoCloseTimer.Stop();
            Close();
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                if (_fadeTimer != null) _fadeTimer.Dispose();
                if (_signalTimer != null) _signalTimer.Dispose();
                if (_caretTimer != null) _caretTimer.Dispose();
                if (_autoCloseTimer != null) _autoCloseTimer.Dispose();
                if (_fontSearch != null) _fontSearch.Dispose();
                if (_fontSearchPlaceholder != null) _fontSearchPlaceholder.Dispose();
                if (_fontBadge != null) _fontBadge.Dispose();
                if (_fontRowRegular != null) _fontRowRegular.Dispose();
                if (_fontRowBold != null) _fontRowBold.Dispose();
                if (_fontPill != null) _fontPill.Dispose();
                if (_fontTitle != null) _fontTitle.Dispose();
                if (_fontMeta != null) _fontMeta.Dispose();
                if (_fontFooter != null) _fontFooter.Dispose();
                if (_fontFooterBold != null) _fontFooterBold.Dispose();
                if (_fontEmpty != null) _fontEmpty.Dispose();
                foreach (KeyValuePair<string, Bitmap> kv in _thumbnailCache)
                {
                    if (kv.Value != null)
                        kv.Value.Dispose();
                }
                _thumbnailCache.Clear();
            }
            base.Dispose(disposing);
        }
    }
}
