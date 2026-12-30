using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace GlazeControlCenter
{
    internal sealed class ControlCenterForm : Form
    {
        private const int DWMWA_USE_IMMERSIVE_DARK_MODE = 20;
        private const int DWMWA_WINDOW_CORNER_PREFERENCE = 33;
        private const int DWMWCP_DONOTROUND = 1;
        private const int DWMWCP_ROUND = 2;
        private const uint MONITOR_DEFAULTTONEAREST = 2;
        private const int MDT_EFFECTIVE_DPI = 0;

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

        private readonly string _homeDir;
        private readonly EventWaitHandle _closeSignal;
        private readonly bool _demoMode;
        private readonly IntPtr _sourceHwnd;
        private readonly float _scale;

        private ControlCenterTheme _theme;
        private readonly ControlCenterModel _model = new ControlCenterModel();
        private ControlCenterLayout _layout;

        private Bitmap _albumArt;
        private readonly System.Windows.Forms.Timer _fadeTimer;
        private readonly System.Windows.Forms.Timer _signalTimer;
        private readonly System.Windows.Forms.Timer _refreshTimer;
        private readonly System.Windows.Forms.Timer _autoCloseTimer;
        private readonly ToolTip _toolTip = new ToolTip();

        private readonly string _fontFamily;
        private readonly Font _fontHeader;
        private readonly Font _fontClock;
        private readonly Font _fontTileTitle;
        private readonly Font _fontTileSub;
        private readonly Font _fontKeycap;
        private readonly Font _fontSliderVal;
        private readonly Font _fontMediaSource;
        private readonly Font _fontMediaTitle;
        private readonly Font _fontMediaArtist;
        private readonly Font _fontFooter;

        private int _hoverHeader = -1;
        private int _hoverToggle = -1;
        private int _hoverSlider = -1;
        private int _hoverMediaBtn = -1;
        private int _draggingSlider = -1;
        private long _lastDdcDispatchTicks;
        private bool _closing;

        public ControlCenterForm(string homeDir, EventWaitHandle closeSignal, bool demoMode, int autoCloseMs)
        {
            _homeDir = homeDir;
            _closeSignal = closeSignal;
            _demoMode = demoMode;
            _sourceHwnd = GetForegroundWindow();
            _theme = ControlCenterTheme.Load(homeDir);
            _scale = ResolveMonitorScale(_sourceHwnd);

            Screen targetScreen = _sourceHwnd != IntPtr.Zero
                ? Screen.FromHandle(_sourceHwnd)
                : Screen.FromPoint(Cursor.Position);
            Rectangle work = targetScreen.WorkingArea;

            int w = (int)Math.Round(ControlCenterLayout.LogicalWidth * _scale);
            int h = (int)Math.Round(ControlCenterLayout.LogicalHeight * _scale);
            int margin = (int)Math.Round(10 * _scale);

            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            Width = w;
            Height = h;
            Left = work.Right - w - margin;
            Top = work.Top + margin;
            TopMost = true;
            ShowInTaskbar = false;
            KeyPreview = true;
            DoubleBuffered = true;
            BackColor = _theme.Base;
            Opacity = demoMode ? (_theme.IsSolid ? 1.0 : 0.96) : 0.0;
            Text = "GlazeWM Flow Control Center";

            SetStyle(
                ControlStyles.AllPaintingInWmPaint |
                ControlStyles.UserPaint |
                ControlStyles.OptimizedDoubleBuffer |
                ControlStyles.ResizeRedraw,
                true);

            _fontFamily = ResolveFontFamily();
            _fontHeader = new Font(_fontFamily, 10.0f, FontStyle.Bold, GraphicsUnit.Point);
            _fontClock = new Font(_fontFamily, 9.0f, FontStyle.Regular, GraphicsUnit.Point);
            _fontTileTitle = new Font(_fontFamily, 9.0f, FontStyle.Bold, GraphicsUnit.Point);
            _fontTileSub = new Font(_fontFamily, 7.8f, FontStyle.Regular, GraphicsUnit.Point);
            _fontKeycap = new Font(_fontFamily, 7.0f, FontStyle.Bold, GraphicsUnit.Point);
            _fontSliderVal = new Font(_fontFamily, 8.8f, FontStyle.Bold, GraphicsUnit.Point);
            _fontMediaSource = new Font(_fontFamily, 7.2f, FontStyle.Bold, GraphicsUnit.Point);
            _fontMediaTitle = new Font(_fontFamily, 10.0f, FontStyle.Bold, GraphicsUnit.Point);
            _fontMediaArtist = new Font(_fontFamily, 8.5f, FontStyle.Regular, GraphicsUnit.Point);
            _fontFooter = new Font(_fontFamily, 7.6f, FontStyle.Regular, GraphicsUnit.Point);

            _layout = ControlCenterLayout.Compute(ClientSize.Width, ClientSize.Height, _scale);

            _fadeTimer = new System.Windows.Forms.Timer { Interval = 14 };
            _fadeTimer.Tick += OnFadeTick;

            _signalTimer = new System.Windows.Forms.Timer { Interval = 45 };
            _signalTimer.Tick += delegate
            {
                if (_closeSignal != null && _closeSignal.WaitOne(0))
                    CloseSafely();
            };

            _refreshTimer = new System.Windows.Forms.Timer { Interval = 1000 };
            _refreshTimer.Tick += delegate
            {
                if (!_demoMode && !_closing)
                {
                    RefreshFastState();
                    RefreshMediaAsync();
                }
            };

            if (autoCloseMs > 0)
            {
                _autoCloseTimer = new System.Windows.Forms.Timer { Interval = autoCloseMs };
                _autoCloseTimer.Tick += delegate
                {
                    _autoCloseTimer.Stop();
                    CloseSafely();
                };
            }

            if (_demoMode)
                PopulateDemoState();
            else
                RefreshAllState();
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

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            ApplyDwmAttributes();
        }

        private void ApplyDwmAttributes()
        {
            try
            {
                int dark = _theme.IsLight ? 0 : 1;
                DwmSetWindowAttribute(Handle, DWMWA_USE_IMMERSIVE_DARK_MODE, ref dark, sizeof(int));
                int corner = _theme.IsSquare ? DWMWCP_DONOTROUND : DWMWCP_ROUND;
                DwmSetWindowAttribute(Handle, DWMWA_WINDOW_CORNER_PREFERENCE, ref corner, sizeof(int));
            }
            catch { }
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            try { SetForegroundWindow(Handle); } catch { }
            Activate();
            Focus();
            if (!_demoMode) _fadeTimer.Start();
            _signalTimer.Start();
            _refreshTimer.Start();
            if (_autoCloseTimer != null) _autoCloseTimer.Start();
        }

        protected override void OnDeactivate(EventArgs e)
        {
            base.OnDeactivate(e);
            if (!_demoMode && !_closing)
                CloseSafely();
        }

        private void PopulateDemoState()
        {
            _model.VolumePercent = 68;
            _model.VolumeMuted = false;
            _model.BrightnessPercent = 80;
            _model.BrightnessLoading = false;
            _model.BrightnessAvailable = true;
            _model.NightLightEnabled = true;
            _model.NightLightKelvin = 4200;
            _model.DndEnabled = false;
            _model.DeepWorkActive = true;
            _model.DeepWorkBadge = "Foco 24m";
            _model.CaffeineActive = true;
            _model.IsLight = _theme.IsLight;
            _model.IsSquare = _theme.IsSquare;
            _model.MediaLoading = false;
            _model.HasMedia = true;
            _model.MediaPlaying = true;
            _model.MediaSource = "SPOTIFY";
            _model.MediaTitle = "Midnight City (Synthwave)";
            _model.MediaArtist = "M83 · Hurry Up, We're Dreaming";
            _model.MediaPositionSec = 142;
            _model.MediaDurationSec = 243;
            _albumArt = BuildDemoAlbumArt(128, _theme);
        }

        private static Bitmap BuildDemoAlbumArt(int size, ControlCenterTheme t)
        {
            Bitmap bmp = new Bitmap(size, size);
            using (Graphics g = Graphics.FromImage(bmp))
            {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                using (LinearGradientBrush br = new LinearGradientBrush(
                    new Rectangle(0, 0, size, size), t.Pine, t.Iris, 45f))
                {
                    g.FillRectangle(br, 0, 0, size, size);
                }
                using (SolidBrush sun = new SolidBrush(Color.FromArgb(220, t.Rose)))
                {
                    g.FillEllipse(sun, size * 0.24f, size * 0.18f, size * 0.52f, size * 0.52f);
                }
                using (SolidBrush dark = new SolidBrush(Color.FromArgb(165, t.Base)))
                {
                    g.FillRectangle(dark, 0, size * 0.62f, size, size * 0.38f);
                }
                using (Pen line = new Pen(Color.FromArgb(180, t.Gold), 2f))
                {
                    g.DrawLine(line, 0, size * 0.62f, size, size * 0.62f);
                }
            }
            return bmp;
        }

        private void RefreshAllState()
        {
            RefreshFastState();
            RefreshBrightnessAsync();
            RefreshMediaAsync();
        }

        private void RefreshFastState()
        {
            int vol;
            bool muted;
            if (SystemBridge.GetVolume(out vol, out muted))
            {
                if (_draggingSlider != (int)SliderId.Volume)
                    _model.VolumePercent = vol;
                _model.VolumeMuted = muted;
            }
            _model.DndEnabled = SystemBridge.GetDnd();

            bool dwActive;
            string dwBadge;
            SystemBridge.LoadDeepWork(_homeDir, out dwActive, out dwBadge);
            _model.DeepWorkActive = dwActive;
            _model.DeepWorkBadge = dwBadge;

            _model.CaffeineActive = SystemBridge.GetCaffeine(_homeDir);

            bool nlOn;
            int nlK;
            SystemBridge.LoadNightLight(_homeDir, out nlOn, out nlK);
            if (_draggingSlider != (int)SliderId.NightLight)
            {
                _model.NightLightEnabled = nlOn;
                _model.NightLightKelvin = nlK;
            }

            _model.IsLight = _theme.IsLight;
            _model.IsSquare = _theme.IsSquare;
            Invalidate();
        }

        private void RefreshBrightnessAsync()
        {
            IntPtr hwnd = _sourceHwnd;
            ThreadPool.QueueUserWorkItem(delegate
            {
                int b;
                bool ok = SystemBridge.GetBrightness(hwnd, out b);
                SafeUi(delegate
                {
                    _model.BrightnessLoading = false;
                    _model.BrightnessAvailable = ok;
                    if (ok && _draggingSlider != (int)SliderId.Brightness)
                        _model.BrightnessPercent = b;
                    Invalidate(_layout.SlidersCardRect);
                });
            });
        }

        private void RefreshMediaAsync()
        {
            ThreadPool.QueueUserWorkItem(delegate
            {
                MediaSnapshot snap = SystemBridge.QueryMedia();
                SafeUi(delegate
                {
                    _model.MediaLoading = false;
                    _model.HasMedia = snap.HasSession;
                    _model.MediaPlaying = snap.IsPlaying;
                    _model.MediaTitle = snap.Title;
                    _model.MediaArtist = snap.Artist;
                    _model.MediaSource = snap.SourceApp;
                    _model.MediaPositionSec = snap.PositionSec;
                    _model.MediaDurationSec = snap.DurationSec;
                    if (_albumArt != null) { try { _albumArt.Dispose(); } catch { } }
                    _albumArt = snap.AlbumArt;
                    snap.AlbumArt = null;
                    snap.Dispose();
                    Invalidate(_layout.MediaCardRect);
                });
            });
        }

        private void SafeUi(Action action)
        {
            try
            {
                if (!IsDisposed && IsHandleCreated)
                    BeginInvoke(action);
            }
            catch { }
        }

        // --- Keyboard Navigation & Hotkeys ---
        protected override bool ProcessCmdKey(ref Message msg, Keys keyData)
        {
            if (keyData == Keys.Escape)
            {
                CloseSafely();
                return true;
            }
            if (keyData == Keys.Tab)
            {
                _model.MoveFocusStep(1);
                Invalidate();
                return true;
            }
            if (keyData == (Keys.Shift | Keys.Tab))
            {
                _model.MoveFocusStep(-1);
                Invalidate();
                return true;
            }

            Keys bare = keyData & Keys.KeyCode;
            bool noMod = (keyData & (Keys.Control | Keys.Alt)) == 0;
            if (noMod)
            {
                if (bare == Keys.Down || bare == Keys.J)
                {
                    _model.MoveFocusVertical(1);
                    Invalidate();
                    return true;
                }
                if (bare == Keys.Up || bare == Keys.K)
                {
                    _model.MoveFocusVertical(-1);
                    Invalidate();
                    return true;
                }
                if (bare == Keys.Left || bare == Keys.H)
                {
                    HandleHorizontalKey(-1);
                    return true;
                }
                if (bare == Keys.Right || bare == Keys.L)
                {
                    HandleHorizontalKey(1);
                    return true;
                }
                if (bare == Keys.Enter || bare == Keys.Space)
                {
                    ActivateFocused();
                    return true;
                }
                if (bare == Keys.D1) { TriggerToggle(ToggleId.Dnd); return true; }
                if (bare == Keys.D2) { TriggerToggle(ToggleId.DeepWork); return true; }
                if (bare == Keys.D3) { TriggerToggle(ToggleId.Caffeine); return true; }
                if (bare == Keys.D4) { TriggerToggle(ToggleId.NightLight); return true; }
                if (bare == Keys.D5) { TriggerToggle(ToggleId.Appearance); return true; }
                if (bare == Keys.D6) { TriggerToggle(ToggleId.Corners); return true; }
                if (bare == Keys.M) { ToggleVolumeMute(); return true; }
                if (bare == Keys.P) { TriggerMedia(1); return true; }
                if (bare == Keys.OemOpenBrackets) { TriggerMedia(0); return true; }
                if (bare == Keys.OemCloseBrackets) { TriggerMedia(2); return true; }
            }
            return base.ProcessCmdKey(ref msg, keyData);
        }

        private void HandleHorizontalKey(int dir)
        {
            _model.KeyboardFocusVisible = true;
            if (_model.Focus.Kind == FocusZoneKind.Slider)
            {
                SliderId sid = (SliderId)_model.Focus.Index;
                if (sid == SliderId.Volume)
                {
                    ApplyVolumeSlider(_model.VolumePercent + dir * 4);
                }
                else if (sid == SliderId.Brightness && _model.BrightnessAvailable)
                {
                    ApplyBrightnessSlider(_model.BrightnessPercent + dir * 5);
                }
                else if (sid == SliderId.NightLight)
                {
                    int curK = _model.NightLightEnabled ? _model.NightLightKelvin : ControlCenterModel.MaxKelvin;
                    // Moving right increases warmth (lower Kelvin), moving left cools toward 6500K
                    int nextK = ControlCenterModel.ClampKelvin(curK - dir * 300);
                    ApplyNightLightKelvin(nextK);
                }
                Invalidate();
                return;
            }
            _model.MoveFocusStep(dir);
            Invalidate();
        }

        private void ActivateFocused()
        {
            _model.KeyboardFocusVisible = true;
            switch (_model.Focus.Kind)
            {
                case FocusZoneKind.Toggle:
                    TriggerToggle((ToggleId)_model.Focus.Index);
                    break;
                case FocusZoneKind.Slider:
                    if (_model.Focus.Index == (int)SliderId.Volume)
                        ToggleVolumeMute();
                    else if (_model.Focus.Index == (int)SliderId.NightLight)
                        TriggerToggle(ToggleId.NightLight);
                    break;
                case FocusZoneKind.MediaControl:
                    TriggerMedia(_model.Focus.Index);
                    break;
                case FocusZoneKind.HeaderAction:
                    TriggerHeaderAction(_model.Focus.Index);
                    break;
            }
        }

        // --- Actions ---
        private void TriggerHeaderAction(int idx)
        {
            string exe = null;
            string args = string.Empty;
            if (idx == 0) exe = Path.Combine(_homeDir, @".glzr\palette-switcher\glazewm-palette-switcher.exe");
            else if (idx == 1) { exe = Path.Combine(_homeDir, @".glzr\flow\glazewm-flow.exe"); args = "capture"; }
            else if (idx == 2) exe = Path.Combine(_homeDir, @".glzr\power-menu\glazewm-power-menu.exe");

            if (!string.IsNullOrEmpty(exe) && File.Exists(exe))
            {
                CloseSafely();
                SystemBridge.LaunchProcessHidden(exe, args);
            }
        }

        private void TriggerToggle(ToggleId id)
        {
            switch (id)
            {
                case ToggleId.Dnd:
                {
                    bool en;
                    if (SystemBridge.ToggleDnd(out en))
                        _model.DndEnabled = en;
                    break;
                }
                case ToggleId.DeepWork:
                {
                    _model.DeepWorkActive = !_model.DeepWorkActive;
                    _model.DeepWorkBadge = _model.DeepWorkActive ? "Foco 25m" : string.Empty;
                    SystemBridge.ToggleDeepWork(_homeDir);
                    break;
                }
                case ToggleId.Caffeine:
                {
                    _model.CaffeineActive = SystemBridge.ToggleCaffeine(_homeDir);
                    break;
                }
                case ToggleId.NightLight:
                {
                    bool nextOn = !_model.NightLightEnabled;
                    int k = _model.NightLightKelvin < ControlCenterModel.MaxKelvin ? _model.NightLightKelvin : 4200;
                    _model.NightLightEnabled = nextOn;
                    _model.NightLightKelvin = k;
                    SystemBridge.ApplyNightLight(_homeDir, nextOn, k);
                    break;
                }
                case ToggleId.Appearance:
                {
                    if (_model.AppearanceBusy) return;
                    _model.AppearanceBusy = true;
                    string nextVariant = _model.IsLight ? "dark" : "light";
                    string preset = _theme.PresetSlug;
                    string repo = SystemBridge.ResolveRepoRoot(_homeDir);
                    string script = Path.Combine(repo, @"scripts\switch_palette.ps1");
                    Invalidate();
                    ThreadPool.QueueUserWorkItem(delegate
                    {
                        if (File.Exists(script))
                        {
                            try
                            {
                                Process p = Process.Start(new ProcessStartInfo
                                {
                                    FileName = "powershell.exe",
                                    Arguments = string.Format("-NoProfile -ExecutionPolicy Bypass -File \"{0}\" -Preset \"{1}\" -Variant {2}", script, preset, nextVariant),
                                    UseShellExecute = false,
                                    CreateNoWindow = true
                                });
                                if (p != null) p.WaitForExit(15000);
                            }
                            catch { }
                        }
                        SafeUi(delegate
                        {
                            _theme = ControlCenterTheme.Load(_homeDir);
                            _model.IsLight = _theme.IsLight;
                            _model.AppearanceBusy = false;
                            BackColor = _theme.Base;
                            ApplyDwmAttributes();
                            Invalidate();
                        });
                    });
                    break;
                }
                case ToggleId.Corners:
                {
                    if (_model.CornersBusy) return;
                    _model.CornersBusy = true;
                    string nextStyle = _model.IsSquare ? "rounded" : "square";
                    string repo = SystemBridge.ResolveRepoRoot(_homeDir);
                    string script = Path.Combine(repo, @"scripts\sync_corners.py");
                    Invalidate();
                    ThreadPool.QueueUserWorkItem(delegate
                    {
                        if (File.Exists(script))
                        {
                            try
                            {
                                Process p = Process.Start(new ProcessStartInfo
                                {
                                    FileName = "python",
                                    Arguments = string.Format("\"{0}\" --set {1} --apply", script, nextStyle),
                                    UseShellExecute = false,
                                    CreateNoWindow = true
                                });
                                if (p != null) p.WaitForExit(10000);
                            }
                            catch { }
                        }
                        SafeUi(delegate
                        {
                            _theme = ControlCenterTheme.Load(_homeDir);
                            _model.IsSquare = _theme.IsSquare;
                            _model.CornersBusy = false;
                            ApplyDwmAttributes();
                            Invalidate();
                        });
                    });
                    break;
                }
            }
            Invalidate();
        }

        private void ToggleVolumeMute()
        {
            bool muted;
            if (SystemBridge.ToggleMute(out muted))
            {
                _model.VolumeMuted = muted;
                Invalidate(_layout.SlidersCardRect);
            }
        }

        private void ApplyVolumeSlider(int percent)
        {
            int p = ControlCenterModel.ClampPercent(percent);
            _model.VolumePercent = p;
            if (p > 0) _model.VolumeMuted = false;
            SystemBridge.SetVolume(p, true);
            Invalidate(_layout.SlidersCardRect);
        }

        private void ApplyBrightnessSlider(int percent)
        {
            int p = ControlCenterModel.ClampPercent(percent);
            _model.BrightnessPercent = p;
            Invalidate(_layout.SlidersCardRect);
            long now = Stopwatch.GetTimestamp();
            long elapsedMs = (now - _lastDdcDispatchTicks) * 1000 / Stopwatch.Frequency;
            if (elapsedMs < 60 && _draggingSlider == (int)SliderId.Brightness)
                return;
            _lastDdcDispatchTicks = now;
            IntPtr hwnd = _sourceHwnd;
            ThreadPool.QueueUserWorkItem(delegate { SystemBridge.SetBrightness(hwnd, p); });
        }

        private void ApplyNightLightKelvin(int kelvin)
        {
            int k = ControlCenterModel.ClampKelvin(kelvin);
            bool on = k < ControlCenterModel.MaxKelvin;
            _model.NightLightEnabled = on;
            if (on) _model.NightLightKelvin = k;
            SystemBridge.ApplyNightLight(_homeDir, on, on ? k : _model.NightLightKelvin);
            Invalidate();
        }

        private void TriggerMedia(int idx)
        {
            if (!_model.HasMedia) return;
            string cmd = idx == 0 ? "prev" : (idx == 2 ? "next" : "toggle");
            if (cmd == "toggle") _model.MediaPlaying = !_model.MediaPlaying;
            Invalidate(_layout.MediaCardRect);
            ThreadPool.QueueUserWorkItem(delegate
            {
                SystemBridge.SendMediaCommand(cmd);
                Thread.Sleep(180);
                RefreshMediaAsync();
            });
        }

        // --- Mouse Interaction ---
        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            if (_draggingSlider >= 0)
            {
                UpdateSliderFromX(_draggingSlider, e.X);
                return;
            }

            int hHead = HitTestArray(_layout.HeaderButtons, e.Location);
            int hTog = HitTestArray(_layout.ToggleRects, e.Location);
            int hSld = HitTestArray(_layout.SliderRowRects, e.Location);
            int hMed = HitTestArray(_layout.MediaButtons, e.Location);

            if (hHead != _hoverHeader || hTog != _hoverToggle || hSld != _hoverSlider || hMed != _hoverMediaBtn)
            {
                _hoverHeader = hHead;
                _hoverToggle = hTog;
                _hoverSlider = hSld;
                _hoverMediaBtn = hMed;
                bool anyHand = hHead >= 0 || hTog >= 0 || hSld >= 0 || (hMed >= 0 && _model.HasMedia);
                Cursor = anyHand ? Cursors.Hand : Cursors.Default;
                if (hHead == 0) _toolTip.SetToolTip(this, "Palette Switcher (Alt+Shift+T)");
                else if (hHead == 1) _toolTip.SetToolTip(this, "Quick Capture (Alt+Shift+G)");
                else if (hHead == 2) _toolTip.SetToolTip(this, "Power Menu (Alt+X)");
                else _toolTip.SetToolTip(this, string.Empty);
                Invalidate();
            }
        }

        protected override void OnMouseDown(MouseEventArgs e)
        {
            base.OnMouseDown(e);
            if (e.Button != MouseButtons.Left) return;
            _model.KeyboardFocusVisible = false;

            int hHead = HitTestArray(_layout.HeaderButtons, e.Location);
            if (hHead >= 0) { TriggerHeaderAction(hHead); return; }

            int hTog = HitTestArray(_layout.ToggleRects, e.Location);
            if (hTog >= 0) { TriggerToggle((ToggleId)hTog); return; }

            int hIcon = HitTestArray(_layout.SliderIconRects, e.Location);
            if (hIcon == (int)SliderId.Volume) { ToggleVolumeMute(); return; }
            if (hIcon == (int)SliderId.NightLight) { TriggerToggle(ToggleId.NightLight); return; }

            int hTrack = HitTestArray(_layout.SliderTrackRects, e.Location);
            if (hTrack >= 0)
            {
                if (hTrack == (int)SliderId.Brightness && !_model.BrightnessAvailable) return;
                _draggingSlider = hTrack;
                Capture = true;
                UpdateSliderFromX(hTrack, e.X);
                return;
            }

            int hMed = HitTestArray(_layout.MediaButtons, e.Location);
            if (hMed >= 0) { TriggerMedia(hMed); return; }
        }

        protected override void OnMouseUp(MouseEventArgs e)
        {
            base.OnMouseUp(e);
            if (_draggingSlider == (int)SliderId.Brightness)
            {
                IntPtr hwnd = _sourceHwnd;
                int finalPct = _model.BrightnessPercent;
                ThreadPool.QueueUserWorkItem(delegate { SystemBridge.SetBrightness(hwnd, finalPct); });
            }
            _draggingSlider = -1;
            Capture = false;
        }

        private void UpdateSliderFromX(int sliderIdx, int mouseX)
        {
            Rectangle tr = _layout.SliderTrackRects[sliderIdx];
            double ratio = (double)(mouseX - tr.Left) / Math.Max(1, tr.Width);
            if (ratio < 0.0) ratio = 0.0;
            if (ratio > 1.0) ratio = 1.0;

            if (sliderIdx == (int)SliderId.Volume)
                ApplyVolumeSlider((int)Math.Round(ratio * 100.0));
            else if (sliderIdx == (int)SliderId.Brightness && _model.BrightnessAvailable)
                ApplyBrightnessSlider((int)Math.Round(ratio * 100.0));
            else if (sliderIdx == (int)SliderId.NightLight)
                ApplyNightLightKelvin(ControlCenterModel.RatioToKelvin(ratio));
        }

        private static int HitTestArray(Rectangle[] rects, Point p)
        {
            for (int i = 0; i < rects.Length; i++)
                if (rects[i].Contains(p)) return i;
            return -1;
        }

        // --- Rendering (8px Bento Grid + Palette Tokens) ---
        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;

            float radLg = _theme.IsSquare ? 0f : 14f * _scale;
            float radMd = _theme.IsSquare ? 0f : 11f * _scale;
            float radSm = _theme.IsSquare ? 0f : 8f * _scale;

            using (SolidBrush bg = new SolidBrush(_theme.Base))
                g.FillRectangle(bg, ClientRectangle);

            // Hairline outer border matching Windows 11 DWMWCP_ROUND (8px) or Square (0px)
            float winRad = _theme.IsSquare ? 0f : 8f * _scale;
            using (GraphicsPath borderPath = RoundedRect(new RectangleF(0.6f, 0.6f, ClientSize.Width - 1.2f, ClientSize.Height - 1.2f), winRad))
            using (Pen borderPen = new Pen(ControlCenterTheme.Blend(_theme.Overlay, _theme.Rose, 0.35), 1.25f))
                g.DrawPath(borderPen, borderPath);

            DrawHeader(g, radSm);
            DrawToggles(g, radMd);
            DrawSlidersCard(g, radLg);
            DrawMediaCard(g, radLg, radSm);
            DrawFooter(g);
        }

        private void DrawHeader(Graphics g, float radSm)
        {
            Rectangle hr = _layout.HeaderRect;
            int dotSize = (int)Math.Round(9 * _scale);
            int dotY = hr.Top + (hr.Height - dotSize) / 2;
            using (SolidBrush dotBr = new SolidBrush(_theme.Rose))
                g.FillEllipse(dotBr, hr.Left, dotY, dotSize, dotSize);

            string title = _theme.PresetDisplayName;
            if (title.Length > 20) title = title.Substring(0, 19) + "…";
            int textX = hr.Left + dotSize + (int)Math.Round(9 * _scale);
            using (SolidBrush txtBr = new SolidBrush(_theme.Text))
            using (SolidBrush subBr = new SolidBrush(_theme.Subtle))
            {
                g.DrawString(title, _fontHeader, txtBr, textX, hr.Top + (int)Math.Round(2 * _scale));
                string meta = DateTime.Now.ToString("HH:mm") + "  ·  " + (_theme.IsLight ? "Light" : "Dark");
                g.DrawString(meta, _fontClock, subBr, textX, hr.Top + (int)Math.Round(20 * _scale));
            }

            for (int i = 0; i < 3; i++)
            {
                Rectangle br = _layout.HeaderButtons[i];
                bool hovered = _hoverHeader == i;
                bool focused = _model.KeyboardFocusVisible && _model.Focus.EqualsTarget(new FocusTarget(FocusZoneKind.HeaderAction, i));
                Color fill = hovered ? _theme.Overlay : _theme.Surface;
                Color stroke = focused ? _theme.Rose : (hovered ? _theme.Rose : _theme.Overlay);
                using (GraphicsPath path = RoundedRect(br, radSm))
                using (SolidBrush fillBr = new SolidBrush(fill))
                using (Pen pen = new Pen(stroke, focused ? 1.8f : 1f))
                {
                    g.FillPath(fillBr, path);
                    g.DrawPath(pen, path);
                }
                Color iconCol = hovered ? _theme.Rose : _theme.Subtle;
                DrawHeaderIcon(g, i, br, iconCol);
            }
        }

        private void DrawToggles(Graphics g, float radMd)
        {
            for (int i = 0; i < 6; i++)
            {
                ToggleId id = (ToggleId)i;
                Rectangle tr = _layout.ToggleRects[i];
                bool active = _model.IsToggleActive(id);
                bool hovered = _hoverToggle == i;
                bool focused = _model.KeyboardFocusVisible && _model.Focus.EqualsTarget(new FocusTarget(FocusZoneKind.Toggle, i));

                Color accent = ToggleAccent(id);
                Color fill = active
                    ? ControlCenterTheme.Blend(_theme.Surface, accent, hovered ? 0.92 : 0.84)
                    : (hovered ? _theme.Overlay : _theme.Surface);
                Color border = focused
                    ? _theme.Text
                    : (active ? accent : (hovered ? ControlCenterTheme.Blend(_theme.Overlay, accent, 0.5) : _theme.Overlay));

                using (GraphicsPath path = RoundedRect(tr, radMd))
                using (SolidBrush fillBr = new SolidBrush(fill))
                using (Pen pen = new Pen(border, focused ? 2.0f : 1.0f))
                {
                    g.FillPath(fillBr, path);
                    g.DrawPath(pen, path);
                }

                Color fg = active ? _theme.ContrastOn(accent) : _theme.Text;
                Color subFg = active ? Color.FromArgb(205, fg) : _theme.Subtle;
                Color badgeFg = active ? Color.FromArgb(145, fg) : _theme.Muted;

                int padX = (int)Math.Round(10 * _scale);
                int padY = (int)Math.Round(9 * _scale);
                int iconSize = (int)Math.Round(16 * _scale);

                DrawToggleIcon(g, id, tr.Left + padX, tr.Top + padY, iconSize, active ? fg : accent);

                // Shortcut badge [1..6]
                using (SolidBrush bBr = new SolidBrush(badgeFg))
                using (StringFormat sfR = new StringFormat { Alignment = StringAlignment.Far })
                {
                    g.DrawString((i + 1).ToString(), _fontKeycap, bBr, tr.Right - padX, tr.Top + padY - (int)Math.Round(1 * _scale), sfR);
                }

                using (SolidBrush tBr = new SolidBrush(fg))
                using (SolidBrush sBr = new SolidBrush(subFg))
                {
                    g.DrawString(_model.GetToggleTitle(id), _fontTileTitle, tBr, tr.Left + padX, tr.Top + (int)Math.Round(29 * _scale));
                    g.DrawString(_model.GetToggleSubtitle(id), _fontTileSub, sBr, tr.Left + padX, tr.Top + (int)Math.Round(45 * _scale));
                }
            }
        }

        private void DrawSlidersCard(Graphics g, float radLg)
        {
            using (GraphicsPath cardPath = RoundedRect(_layout.SlidersCardRect, radLg))
            using (SolidBrush cardBr = new SolidBrush(_theme.Surface))
            using (Pen cardPen = new Pen(_theme.Overlay, 1f))
            {
                g.FillPath(cardBr, cardPath);
                g.DrawPath(cardPen, cardPath);
            }

            // 0 = Volume, 1 = Brightness, 2 = Night Light
            DrawSliderRow(
                g,
                0,
                _model.VolumeMuted ? 0.0 : (_model.VolumePercent / 100.0),
                _model.VolumeMuted ? "MUTE" : (_model.VolumePercent + "%"),
                _model.VolumeMuted ? _theme.Love : _theme.Rose,
                true);

            string brightText = _model.BrightnessLoading
                ? "…"
                : (_model.BrightnessAvailable ? (_model.BrightnessPercent + "%") : "N/A");
            DrawSliderRow(
                g,
                1,
                _model.BrightnessAvailable ? (_model.BrightnessPercent / 100.0) : 0.0,
                brightText,
                _theme.Gold,
                _model.BrightnessAvailable);

            double nlRatio = ControlCenterModel.NightLightSliderRatio(_model.NightLightEnabled, _model.NightLightKelvin);
            string nlText = _model.NightLightEnabled ? (_model.NightLightKelvin + "K") : "6500K";
            DrawSliderRow(
                g,
                2,
                nlRatio,
                nlText,
                _model.NightLightEnabled ? _theme.Gold : _theme.Iris,
                true);
        }

        private void DrawSliderRow(Graphics g, int idx, double ratio, string valueText, Color accent, bool enabled)
        {
            Rectangle row = _layout.SliderRowRects[idx];
            Rectangle iconR = _layout.SliderIconRects[idx];
            Rectangle trackR = _layout.SliderTrackRects[idx];
            bool hovered = _hoverSlider == idx || _draggingSlider == idx;
            bool focused = _model.KeyboardFocusVisible && _model.Focus.EqualsTarget(new FocusTarget(FocusZoneKind.Slider, idx));

            // Icon pill
            Color iconBg = hovered ? _theme.Overlay : _theme.Base;
            float iconRad = _theme.IsSquare ? 0f : 8f * _scale;
            using (GraphicsPath ip = RoundedRect(iconR, iconRad))
            using (SolidBrush ib = new SolidBrush(iconBg))
            {
                g.FillPath(ib, ip);
            }
            DrawSliderIcon(g, idx, iconR, enabled ? accent : _theme.Muted);

            // Capsule track
            float trackRad = _theme.IsSquare ? 0f : (trackR.Height * 0.5f);
            using (GraphicsPath tp = RoundedRect(trackR, trackRad))
            using (SolidBrush tb = new SolidBrush(_theme.Base))
            using (Pen tPen = new Pen(focused ? _theme.Rose : (hovered ? ControlCenterTheme.Blend(_theme.Overlay, accent, 0.45) : _theme.Overlay), focused ? 1.8f : 1.0f))
            {
                g.FillPath(tb, tp);

                double clamped = ratio < 0.0 ? 0.0 : (ratio > 1.0 ? 1.0 : ratio);
                if (enabled && clamped > 0.005)
                {
                    int fillW = Math.Max(trackR.Height, (int)Math.Round(trackR.Width * clamped));
                    if (fillW > trackR.Width) fillW = trackR.Width;
                    Rectangle fillR = new Rectangle(trackR.Left, trackR.Top, fillW, trackR.Height);
                    g.SetClip(tp);
                    using (GraphicsPath fp = RoundedRect(fillR, trackRad))
                    using (LinearGradientBrush fb = new LinearGradientBrush(
                        trackR,
                        ControlCenterTheme.Blend(accent, _theme.Base, 0.15),
                        accent,
                        0f))
                    {
                        g.FillPath(fb, fp);
                    }
                    // Subtle pill handle near right edge of fill (HyprPanel / macOS slider feel)
                    int handleW = Math.Max(3, (int)Math.Round(3.5f * _scale));
                    int handleH = Math.Max(8, trackR.Height - (int)Math.Round(12 * _scale));
                    int hx = fillR.Right - handleW - (int)Math.Round(7 * _scale);
                    int hy = trackR.Top + (trackR.Height - handleH) / 2;
                    if (hx >= trackR.Left + 4)
                    {
                        using (GraphicsPath hp = RoundedRect(new RectangleF(hx, hy, handleW, handleH), handleW * 0.5f))
                        using (SolidBrush hb = new SolidBrush(Color.FromArgb(hovered ? 235 : 175, _theme.ContrastOn(accent))))
                            g.FillPath(hb, hp);
                    }
                    g.ResetClip();
                }
                g.DrawPath(tPen, tp);
            }

            // Right-aligned tabular value
            Rectangle valR = new Rectangle(trackR.Right + (int)Math.Round(6 * _scale), row.Top, row.Right - trackR.Right - (int)Math.Round(6 * _scale), row.Height);
            using (SolidBrush vb = new SolidBrush(enabled ? _theme.Text : _theme.Muted))
            using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Far, LineAlignment = StringAlignment.Center })
            {
                g.DrawString(valueText, _fontSliderVal, vb, valR, sf);
            }
        }

        private void DrawMediaCard(Graphics g, float radLg, float radSm)
        {
            Rectangle mc = _layout.MediaCardRect;
            using (GraphicsPath mp = RoundedRect(mc, radLg))
            using (SolidBrush mb = new SolidBrush(_theme.Surface))
            using (Pen pen = new Pen(_theme.Overlay, 1f))
            {
                g.FillPath(mb, mp);
                g.DrawPath(pen, mp);
            }

            // Album art container
            Rectangle ar = _layout.AlbumArtRect;
            using (GraphicsPath ap = RoundedRect(ar, radSm))
            {
                if (_model.HasMedia && _albumArt != null)
                {
                    Region prevClip = g.Clip;
                    g.SetClip(ap);
                    g.DrawImage(_albumArt, ar);
                    g.Clip = prevClip;
                }
                else
                {
                    using (SolidBrush ab = new SolidBrush(_theme.Base))
                        g.FillPath(ab, ap);
                    DrawMusicNoteIcon(g, ar, _model.HasMedia ? _theme.Rose : _theme.Muted);
                }
                using (Pen aPen = new Pen(Color.FromArgb(140, _theme.Overlay), 1f))
                    g.DrawPath(aPen, ap);
            }

            int infoX = _layout.MediaProgressRect.Left;
            int infoW = _layout.MediaProgressRect.Width;

            if (_model.MediaLoading)
            {
                using (SolidBrush sk = new SolidBrush(_theme.Overlay))
                {
                    g.FillRectangle(sk, infoX, mc.Top + (int)Math.Round(22 * _scale), (int)(infoW * 0.72), (int)Math.Round(12 * _scale));
                    g.FillRectangle(sk, infoX, mc.Top + (int)Math.Round(42 * _scale), (int)(infoW * 0.48), (int)Math.Round(10 * _scale));
                }
                return;
            }

            if (!_model.HasMedia)
            {
                using (SolidBrush tb = new SolidBrush(_theme.Subtle))
                using (SolidBrush sb = new SolidBrush(_theme.Muted))
                {
                    g.DrawString("Nenhuma mídia ativa", _fontMediaTitle, tb, infoX, mc.Top + (int)Math.Round(28 * _scale));
                    g.DrawString("Spotify, Zen ou mpv aparecem aqui", _fontMediaArtist, sb, infoX, mc.Top + (int)Math.Round(52 * _scale));
                    g.DrawString("com capa e controles SMTC", _fontMediaArtist, sb, infoX, mc.Top + (int)Math.Round(69 * _scale));
                }
                return;
            }

            // Source & playback state pill
            string srcLabel = (string.IsNullOrEmpty(_model.MediaSource) ? "MEDIA" : _model.MediaSource) +
                (_model.MediaPlaying ? "  ·  PLAYING" : "  ·  PAUSED");
            using (SolidBrush srcBr = new SolidBrush(_model.MediaPlaying ? _theme.Rose : _theme.Muted))
                g.DrawString(srcLabel, _fontMediaSource, srcBr, infoX, mc.Top + (int)Math.Round(13 * _scale));

            // Title & artist with clean ellipsis
            using (SolidBrush tb = new SolidBrush(_theme.Text))
            using (SolidBrush ab = new SolidBrush(_theme.Subtle))
            using (StringFormat sfTrim = new StringFormat { Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
            {
                g.DrawString(_model.MediaTitle, _fontMediaTitle, tb, new RectangleF(infoX, mc.Top + (int)Math.Round(27 * _scale), infoW, (int)Math.Round(20 * _scale)), sfTrim);
                string artist = string.IsNullOrEmpty(_model.MediaArtist) ? "Desconhecido" : _model.MediaArtist;
                g.DrawString(artist, _fontMediaArtist, ab, new RectangleF(infoX, mc.Top + (int)Math.Round(46 * _scale), infoW, (int)Math.Round(18 * _scale)), sfTrim);
            }

            // Progress bar
            Rectangle pr = _layout.MediaProgressRect;
            float pRad = _theme.IsSquare ? 0f : pr.Height * 0.5f;
            using (GraphicsPath pp = RoundedRect(pr, pRad))
            using (SolidBrush pb = new SolidBrush(_theme.Base))
            {
                g.FillPath(pb, pp);
                if (_model.MediaDurationSec > 0.5)
                {
                    double frac = Math.Max(0.0, Math.Min(1.0, _model.MediaPositionSec / _model.MediaDurationSec));
                    int fw = Math.Max(2, (int)Math.Round(pr.Width * frac));
                    using (GraphicsPath fp = RoundedRect(new Rectangle(pr.Left, pr.Top, fw, pr.Height), pRad))
                    using (SolidBrush fb = new SolidBrush(_theme.Rose))
                        g.FillPath(fb, fp);
                }
            }

            // Transport buttons + right-aligned timestamp
            for (int i = 0; i < 3; i++)
            {
                Rectangle br = _layout.MediaButtons[i];
                bool isPrimary = i == 1;
                bool hovered = _hoverMediaBtn == i;
                bool focused = _model.KeyboardFocusVisible && _model.Focus.EqualsTarget(new FocusTarget(FocusZoneKind.MediaControl, i));

                Color fill = isPrimary
                    ? (hovered ? ControlCenterTheme.Blend(_theme.Rose, _theme.Text, 0.15) : _theme.Rose)
                    : (hovered ? _theme.Overlay : _theme.Base);
                Color fg = isPrimary ? _theme.ContrastOn(_theme.Rose) : _theme.Text;

                float bRad = _theme.IsSquare ? 0f : (isPrimary ? br.Height * 0.5f : 8f * _scale);
                using (GraphicsPath bp = RoundedRect(br, bRad))
                using (SolidBrush bb = new SolidBrush(fill))
                using (Pen bPen = new Pen(focused ? _theme.Text : (isPrimary ? _theme.Rose : _theme.Overlay), focused ? 1.8f : 1.0f))
                {
                    g.FillPath(bb, bp);
                    g.DrawPath(bPen, bp);
                }
                DrawMediaButtonIcon(g, i, br, fg);
            }

            if (_model.MediaDurationSec > 0.5)
            {
                string ts = ControlCenterModel.FormatTimeSpan(_model.MediaPositionSec) + " / " + ControlCenterModel.FormatTimeSpan(_model.MediaDurationSec);
                Rectangle tsR = new Rectangle(_layout.MediaButtons[2].Right + (int)Math.Round(6 * _scale), _layout.MediaButtons[2].Top, mc.Right - _layout.MediaButtons[2].Right - (int)Math.Round(18 * _scale), _layout.MediaButtons[2].Height);
                using (SolidBrush tsb = new SolidBrush(_theme.Muted))
                using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Far, LineAlignment = StringAlignment.Center })
                    g.DrawString(ts, _fontKeycap, tsb, tsR, sf);
            }
        }

        private void DrawFooter(Graphics g)
        {
            using (SolidBrush br = new SolidBrush(_theme.Muted))
            using (StringFormat sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
            {
                g.DrawString("1-6 toggles  ·  ↑↓ / Tab navegar  ·  ←→ slider  ·  P mídia  ·  Esc fechar", _fontFooter, br, _layout.FooterRect, sf);
            }
        }

        private Color ToggleAccent(ToggleId id)
        {
            switch (id)
            {
                case ToggleId.Dnd: return _theme.Iris;
                case ToggleId.DeepWork: return _theme.Rose;
                case ToggleId.Caffeine: return _theme.Gold;
                case ToggleId.NightLight: return _theme.Gold;
                case ToggleId.Appearance: return _theme.Pine;
                case ToggleId.Corners: return _theme.Iris;
                default: return _theme.Rose;
            }
        }

        // --- Crisp GDI+ Vector Icons ---
        private static void DrawHeaderIcon(Graphics g, int idx, Rectangle r, Color col)
        {
            float cx = r.Left + r.Width * 0.5f;
            float cy = r.Top + r.Height * 0.5f;
            float s = r.Width * 0.28f;
            using (Pen p = new Pen(col, 1.7f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
            using (SolidBrush b = new SolidBrush(col))
            {
                if (idx == 0) // Palette 2x2 swatch grid
                {
                    float g2 = s * 0.18f;
                    float sq = s * 0.82f;
                    g.DrawRectangle(p, cx - sq - g2, cy - sq - g2, sq, sq);
                    g.FillRectangle(b, cx + g2, cy - sq - g2, sq, sq);
                    g.FillRectangle(b, cx - sq - g2, cy + g2, sq, sq);
                    g.DrawRectangle(p, cx + g2, cy + g2, sq, sq);
                }
                else if (idx == 1) // Quick Capture sparkle/plus
                {
                    g.DrawLine(p, cx - s, cy, cx + s, cy);
                    g.DrawLine(p, cx, cy - s, cx, cy + s);
                }
                else // Power
                {
                    g.DrawArc(p, cx - s * 0.9f, cy - s * 0.85f, s * 1.8f, s * 1.8f, -55f, 290f);
                    g.DrawLine(p, cx, cy - s * 1.05f, cx, cy - s * 0.1f);
                }
            }
        }

        private static void DrawToggleIcon(Graphics g, ToggleId id, int x, int y, int size, Color col)
        {
            float cx = x + size * 0.5f;
            float cy = y + size * 0.5f;
            float r = size * 0.44f;
            using (Pen p = new Pen(col, 1.7f) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
            using (SolidBrush b = new SolidBrush(col))
            {
                switch (id)
                {
                    case ToggleId.Dnd:
                        g.DrawArc(p, cx - r, cy - r, r * 2f, r * 2f, 35f, 250f);
                        g.DrawArc(p, cx - r * 0.25f, cy - r * 1.05f, r * 1.5f, r * 1.5f, 95f, 165f);
                        break;
                    case ToggleId.DeepWork:
                        g.DrawEllipse(p, cx - r, cy - r, r * 2f, r * 2f);
                        g.FillEllipse(b, cx - 2.5f, cy - 2.5f, 5f, 5f);
                        break;
                    case ToggleId.Caffeine:
                        g.DrawRectangle(p, cx - r * 0.85f, cy - r * 0.25f, r * 1.3f, r * 1.15f);
                        g.DrawArc(p, cx + r * 0.2f, cy - r * 0.1f, r * 0.65f, r * 0.75f, -90f, 180f);
                        g.DrawLine(p, cx - r * 0.4f, cy - r * 0.55f, cx - r * 0.4f, cy - r * 0.9f);
                        g.DrawLine(p, cx + r * 0.05f, cy - r * 0.55f, cx + r * 0.05f, cy - r * 0.9f);
                        break;
                    case ToggleId.NightLight:
                        g.DrawEllipse(p, cx - r * 0.48f, cy - r * 0.48f, r * 0.96f, r * 0.96f);
                        for (int a = 0; a < 8; a++)
                        {
                            double ang = a * Math.PI / 4.0;
                            g.DrawLine(p,
                                cx + (float)(Math.Cos(ang) * r * 0.76f), cy + (float)(Math.Sin(ang) * r * 0.76f),
                                cx + (float)(Math.Cos(ang) * r * 1.05f), cy + (float)(Math.Sin(ang) * r * 1.05f));
                        }
                        break;
                    case ToggleId.Appearance:
                        g.DrawEllipse(p, cx - r, cy - r, r * 2f, r * 2f);
                        g.FillPie(b, cx - r, cy - r, r * 2f, r * 2f, -90f, 180f);
                        break;
                    case ToggleId.Corners:
                        g.DrawLine(p, cx - r, cy - r * 0.2f, cx - r, cy - r);
                        g.DrawLine(p, cx - r, cy - r, cx - r * 0.2f, cy - r);
                        g.DrawLine(p, cx + r, cy + r * 0.2f, cx + r, cy + r);
                        g.DrawLine(p, cx + r, cy + r, cx + r * 0.2f, cy + r);
                        break;
                }
            }
        }

        private static void DrawSliderIcon(Graphics g, int idx, Rectangle r, Color col)
        {
            float cx = r.Left + r.Width * 0.5f;
            float cy = r.Top + r.Height * 0.5f;
            float s = r.Height * 0.26f;
            using (Pen p = new Pen(col, 1.7f) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
            {
                if (idx == 0) // Speaker
                {
                    PointF[] spk = {
                        new PointF(cx - s * 1.0f, cy - s * 0.45f),
                        new PointF(cx - s * 0.35f, cy - s * 0.45f),
                        new PointF(cx + s * 0.25f, cy - s * 0.95f),
                        new PointF(cx + s * 0.25f, cy + s * 0.95f),
                        new PointF(cx - s * 0.35f, cy + s * 0.45f),
                        new PointF(cx - s * 1.0f, cy + s * 0.45f)
                    };
                    g.DrawPolygon(p, spk);
                    g.DrawArc(p, cx + s * 0.1f, cy - s * 0.65f, s * 1.0f, s * 1.3f, -55f, 110f);
                }
                else if (idx == 1) // Brightness sun
                {
                    g.DrawEllipse(p, cx - s * 0.55f, cy - s * 0.55f, s * 1.1f, s * 1.1f);
                    for (int a = 0; a < 8; a++)
                    {
                        double ang = a * Math.PI / 4.0;
                        g.DrawLine(p,
                            cx + (float)(Math.Cos(ang) * s * 0.85f), cy + (float)(Math.Sin(ang) * s * 0.85f),
                            cx + (float)(Math.Cos(ang) * s * 1.18f), cy + (float)(Math.Sin(ang) * s * 1.18f));
                    }
                }
                else // Night Light crescent
                {
                    g.DrawArc(p, cx - s, cy - s, s * 2f, s * 2f, 40f, 245f);
                    g.DrawArc(p, cx - s * 0.2f, cy - s * 1.05f, s * 1.45f, s * 1.45f, 95f, 165f);
                }
            }
        }

        private static void DrawMusicNoteIcon(Graphics g, Rectangle r, Color col)
        {
            float cx = r.Left + r.Width * 0.5f;
            float cy = r.Top + r.Height * 0.5f;
            float s = r.Width * 0.18f;
            using (Pen p = new Pen(col, 2.2f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
            using (SolidBrush b = new SolidBrush(col))
            {
                g.DrawLine(p, cx - s * 0.4f, cy + s * 0.7f, cx - s * 0.4f, cy - s * 0.9f);
                g.DrawLine(p, cx + s * 0.9f, cy + s * 0.4f, cx + s * 0.9f, cy - s * 1.15f);
                g.DrawLine(p, cx - s * 0.4f, cy - s * 0.9f, cx + s * 0.9f, cy - s * 1.15f);
                g.FillEllipse(b, cx - s * 1.05f, cy + s * 0.45f, s * 0.85f, s * 0.65f);
                g.FillEllipse(b, cx + s * 0.25f, cy + s * 0.15f, s * 0.85f, s * 0.65f);
            }
        }

        private void DrawMediaButtonIcon(Graphics g, int idx, Rectangle r, Color col)
        {
            float cx = r.Left + r.Width * 0.5f;
            float cy = r.Top + r.Height * 0.5f;
            float s = r.Width * 0.20f;
            using (SolidBrush b = new SolidBrush(col))
            using (Pen p = new Pen(col, 1.8f) { StartCap = LineCap.Round, EndCap = LineCap.Round })
            {
                if (idx == 0) // Prev
                {
                    g.DrawLine(p, cx - s * 0.85f, cy - s * 0.85f, cx - s * 0.85f, cy + s * 0.85f);
                    PointF[] tri = { new PointF(cx + s * 0.95f, cy - s * 0.85f), new PointF(cx + s * 0.95f, cy + s * 0.85f), new PointF(cx - s * 0.55f, cy) };
                    g.FillPolygon(b, tri);
                }
                else if (idx == 1) // Play / Pause
                {
                    if (_model.MediaPlaying)
                    {
                        g.FillRectangle(b, cx - s * 0.75f, cy - s * 0.85f, s * 0.52f, s * 1.7f);
                        g.FillRectangle(b, cx + s * 0.23f, cy - s * 0.85f, s * 0.52f, s * 1.7f);
                    }
                    else
                    {
                        PointF[] tri = { new PointF(cx - s * 0.65f, cy - s * 0.95f), new PointF(cx - s * 0.65f, cy + s * 0.95f), new PointF(cx + s * 1.0f, cy) };
                        g.FillPolygon(b, tri);
                    }
                }
                else // Next
                {
                    g.DrawLine(p, cx + s * 0.85f, cy - s * 0.85f, cx + s * 0.85f, cy + s * 0.85f);
                    PointF[] tri = { new PointF(cx - s * 0.95f, cy - s * 0.85f), new PointF(cx - s * 0.95f, cy + s * 0.85f), new PointF(cx + s * 0.55f, cy) };
                    g.FillPolygon(b, tri);
                }
            }
        }

        private static GraphicsPath RoundedRect(RectangleF r, float radius)
        {
            GraphicsPath path = new GraphicsPath();
            if (radius <= 0.1f)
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

        private static float ResolveMonitorScale(IntPtr hwnd)
        {
            try
            {
                IntPtr hMon = MonitorFromWindow(hwnd != IntPtr.Zero ? hwnd : GetForegroundWindow(), MONITOR_DEFAULTTONEAREST);
                uint dx, dy;
                if (hMon != IntPtr.Zero && GetDpiForMonitor(hMon, MDT_EFFECTIVE_DPI, out dx, out dy) == 0 && dx >= 96)
                    return dx / 96.0f;
            }
            catch { }
            return 1.0f;
        }

        private static string ResolveFontFamily()
        {
            string[] cands = { "Inter", "JetBrainsMono Nerd Font", "JetBrainsMono NF", "Segoe UI" };
            for (int i = 0; i < cands.Length; i++)
            {
                try
                {
                    using (Font f = new Font(cands[i], 10f, FontStyle.Regular))
                    {
                        if (string.Equals(f.Name, cands[i], StringComparison.OrdinalIgnoreCase))
                            return cands[i];
                    }
                }
                catch { }
            }
            return "Segoe UI";
        }

        private void OnFadeTick(object sender, EventArgs e)
        {
            double target = _theme.IsSolid ? 1.0 : 0.96;
            double next = Opacity + 0.16;
            if (next >= target)
            {
                Opacity = target;
                _fadeTimer.Stop();
            }
            else
            {
                Opacity = next;
            }
        }

        private void CloseSafely()
        {
            if (_closing) return;
            _closing = true;
            _fadeTimer.Stop();
            _signalTimer.Stop();
            _refreshTimer.Stop();
            if (_autoCloseTimer != null) _autoCloseTimer.Stop();
            Close();
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                _fadeTimer.Dispose();
                _signalTimer.Dispose();
                _refreshTimer.Dispose();
                if (_autoCloseTimer != null) _autoCloseTimer.Dispose();
                _toolTip.Dispose();
                if (_albumArt != null) _albumArt.Dispose();
                _fontHeader.Dispose();
                _fontClock.Dispose();
                _fontTileTitle.Dispose();
                _fontTileSub.Dispose();
                _fontKeycap.Dispose();
                _fontSliderVal.Dispose();
                _fontMediaSource.Dispose();
                _fontMediaTitle.Dispose();
                _fontMediaArtist.Dispose();
                _fontFooter.Dispose();
            }
            base.Dispose(disposing);
        }
    }
}
