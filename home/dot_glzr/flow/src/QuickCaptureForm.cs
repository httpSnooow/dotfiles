using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace GlazeFlow
{
    internal sealed class CaptureTheme
    {
        public Color Base = Color.FromArgb(12, 11, 15);
        public Color Surface = Color.FromArgb(26, 23, 32);
        public Color Overlay = Color.FromArgb(38, 34, 47);
        public Color Muted = Color.FromArgb(110, 106, 134);
        public Color Subtle = Color.FromArgb(144, 140, 170);
        public Color Text = Color.FromArgb(248, 242, 245);
        public Color Rose = Color.FromArgb(190, 163, 199);
        public Color Iris = Color.FromArgb(196, 167, 231);
        public bool IsSquare = false;

        public static CaptureTheme Load(string homeDir)
        {
            CaptureTheme t = new CaptureTheme();
            try
            {
                string themePath = Path.Combine(homeDir, @".glzr\power-menu\theme.json");
                if (File.Exists(themePath))
                {
                    JavaScriptSerializer ser = new JavaScriptSerializer();
                    IDictionary<string, object> obj = ser.DeserializeObject(File.ReadAllText(themePath, Encoding.UTF8)) as IDictionary<string, object>;
                    if (obj != null)
                    {
                        t.Base = ParseHex(obj, "base", t.Base);
                        t.Surface = ParseHex(obj, "surface", t.Surface);
                        t.Overlay = ParseHex(obj, "overlay", t.Overlay);
                        t.Muted = ParseHex(obj, "muted", t.Muted);
                        t.Subtle = ParseHex(obj, "subtle", t.Subtle);
                        t.Text = ParseHex(obj, "text", t.Text);
                        t.Rose = ParseHex(obj, "rose", t.Rose);
                        t.Iris = ParseHex(obj, "sleep", t.Iris);
                    }
                }
            }
            catch { }

            try
            {
                string cornersPath = Path.Combine(homeDir, @".config\colors\corners.local.json");
                if (File.Exists(cornersPath))
                {
                    JavaScriptSerializer ser = new JavaScriptSerializer();
                    IDictionary<string, object> obj = ser.DeserializeObject(File.ReadAllText(cornersPath, Encoding.UTF8)) as IDictionary<string, object>;
                    object styleVal;
                    if (obj != null && obj.TryGetValue("style", out styleVal) && styleVal != null)
                    {
                        t.IsSquare = string.Equals(styleVal.ToString().Trim(), "square", StringComparison.OrdinalIgnoreCase);
                    }
                }
            }
            catch { }

            return t;
        }

        private static Color ParseHex(IDictionary<string, object> obj, string key, Color fallback)
        {
            object v;
            if (!obj.TryGetValue(key, out v) || v == null) return fallback;
            string s = v.ToString().Trim().TrimStart('#');
            if (s.Length != 6) return fallback;
            try
            {
                int r = Convert.ToInt32(s.Substring(0, 2), 16);
                int g = Convert.ToInt32(s.Substring(2, 2), 16);
                int b = Convert.ToInt32(s.Substring(4, 2), 16);
                return Color.FromArgb(r, g, b);
            }
            catch { return fallback; }
        }
    }

    internal sealed class QuickCaptureForm : Form
    {
        private const int DWMWA_WINDOW_CORNER_PREFERENCE = 33;
        private const int DWMWCP_DONOTROUND = 1;
        private const int DWMWCP_ROUND = 2;

        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

        [DllImport("user32.dll")]
        private static extern bool SetForegroundWindow(IntPtr hWnd);

        private readonly CaptureTheme _theme;
        private readonly string _contextLabel;
        private readonly TextBox _input;
        private readonly bool _demoMode;

        public string CapturedNote { get; private set; }

        public QuickCaptureForm(CaptureTheme theme, string contextLabel, string prefill, bool demoMode)
        {
            _theme = theme ?? new CaptureTheme();
            _contextLabel = contextLabel ?? string.Empty;
            _demoMode = demoMode;

            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            ShowInTaskbar = false;
            TopMost = true;
            DoubleBuffered = true;
            KeyPreview = true;
            Width = 580;
            Height = 118;
            BackColor = _theme.Surface;

            Screen scr = Screen.FromPoint(Cursor.Position);
            Left = scr.WorkingArea.Left + (scr.WorkingArea.Width - Width) / 2;
            Top = scr.WorkingArea.Top + (int)(scr.WorkingArea.Height * 0.24);

            Panel inputWrap = new Panel
            {
                Left = 18,
                Top = 44,
                Width = Width - 36,
                Height = 38,
                BackColor = _theme.Overlay,
                Padding = new Padding(10, 8, 10, 6)
            };

            _input = new TextBox
            {
                Dock = DockStyle.Fill,
                BorderStyle = BorderStyle.None,
                BackColor = _theme.Overlay,
                ForeColor = _theme.Text,
                Font = ResolveFont("JetBrainsMono NF", 11.5f, FontStyle.Regular),
                Text = prefill ?? string.Empty
            };
            _input.KeyDown += OnInputKeyDown;
            inputWrap.Controls.Add(_input);
            Controls.Add(inputWrap);

            Deactivate += delegate
            {
                if (!_demoMode && DialogResult == DialogResult.None)
                {
                    DialogResult = DialogResult.Cancel;
                    Close();
                }
            };
        }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            try
            {
                int pref = _theme.IsSquare ? DWMWCP_DONOTROUND : DWMWCP_ROUND;
                DwmSetWindowAttribute(Handle, DWMWA_WINDOW_CORNER_PREFERENCE, ref pref, sizeof(int));
            }
            catch { }
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            try { SetForegroundWindow(Handle); } catch { }
            Activate();
            _input.Focus();
            _input.SelectionStart = _input.Text.Length;
        }

        private void OnInputKeyDown(object sender, KeyEventArgs e)
        {
            if (e.KeyCode == Keys.Escape)
            {
                e.SuppressKeyPress = true;
                DialogResult = DialogResult.Cancel;
                Close();
            }
            else if (e.KeyCode == Keys.Enter)
            {
                e.SuppressKeyPress = true;
                string txt = (_input.Text ?? string.Empty).Trim();
                if (!string.IsNullOrEmpty(txt))
                {
                    CapturedNote = txt;
                    DialogResult = DialogResult.OK;
                }
                else
                {
                    DialogResult = DialogResult.Cancel;
                }
                Close();
            }
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.ClearTypeGridFit;

            // Subtle accent border
            using (Pen borderPen = new Pen(_theme.Rose, 1.5f))
            {
                g.DrawRectangle(borderPen, 0.75f, 0.75f, Width - 1.5f, Height - 1.5f);
            }

            // Header: title + active window context badge
            using (Font titleFont = ResolveFont("JetBrainsMono NF", 9.5f, FontStyle.Bold))
            using (Brush accentBrush = new SolidBrush(_theme.Rose))
            {
                g.DrawString("✦  QUICK CAPTURE", titleFont, accentBrush, 18, 15);
            }

            if (!string.IsNullOrWhiteSpace(_contextLabel))
            {
                string ctx = _contextLabel.Length > 42 ? _contextLabel.Substring(0, 41) + "…" : _contextLabel;
                using (Font ctxFont = ResolveFont("JetBrainsMono NF", 8.5f, FontStyle.Regular))
                using (Brush ctxBrush = new SolidBrush(_theme.Subtle))
                {
                    SizeF sz = g.MeasureString(ctx, ctxFont);
                    g.DrawString(ctx, ctxFont, ctxBrush, Width - 18 - sz.Width, 16);
                }
            }

            // Footer hint
            using (Font footFont = ResolveFont("JetBrainsMono NF", 8.0f, FontStyle.Regular))
            using (Brush mutedBrush = new SolidBrush(_theme.Muted))
            {
                g.DrawString("~/Documents/scratchpad.md", footFont, mutedBrush, 18, 92);
                string hint = "Enter salvar  ·  Esc cancelar";
                SizeF hsz = g.MeasureString(hint, footFont);
                g.DrawString(hint, footFont, mutedBrush, Width - 18 - hsz.Width, 92);
            }
        }

        private static Font ResolveFont(string preferred, float size, FontStyle style)
        {
            try
            {
                Font f = new Font(preferred, size, style);
                if (string.Equals(f.Name, preferred, StringComparison.OrdinalIgnoreCase))
                    return f;
                f.Dispose();
            }
            catch { }
            return new Font("Consolas", size, style);
        }
    }
}
