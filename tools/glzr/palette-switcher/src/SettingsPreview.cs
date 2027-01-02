using System;
using System.Drawing;
using System.Drawing.Drawing2D;

namespace GlazePaletteSwitcher
{
    internal sealed partial class SwitcherForm
    {
        private void DrawStylePreview(Graphics g, Rectangle area, PalettePreset t, bool prompt, string key, TerminalPadding padding = null)
        {
            if (area.Width <= 0 || area.Height <= 0) return;
            GraphicsState saved = g.Save();
            try
            {
                using (GraphicsPath frame = CreateRoundedRect(area, S(12)))
                {
                    g.SetClip(frame, CombineMode.Intersect);
                    using (SolidBrush background = new SolidBrush(t.Background)) g.FillPath(background, frame);
                }
                float scale = Math.Min(area.Width / 400f, area.Height / 190f);
                g.TranslateTransform(area.Left + (area.Width - 400 * scale) / 2, area.Top + (area.Height - 190 * scale) / 2);
                g.ScaleTransform(scale, scale);
                using (Font font = PreviewFont(prompt ? 17 : 12))
                using (StringFormat format = new StringFormat(StringFormat.GenericTypographic))
                {
                    format.FormatFlags |= StringFormatFlags.MeasureTrailingSpaces | StringFormatFlags.NoWrap;
                    format.LineAlignment = StringAlignment.Center;
                    if (padding != null)
                    {
                        var content = new Rectangle(padding[0], padding[2],
                            400 - padding[0] - padding[1], Math.Max(1, 190 - padding[2] - padding[3]));
                        using (var guide = new Pen(Color.FromArgb(128, t.Subtle)) { DashStyle = DashStyle.Dot })
                            g.DrawRectangle(guide, content);
                        g.SetClip(content, CombineMode.Intersect);
                        g.TranslateTransform(content.Left - 24, content.Top - (key == "minimal" ? 82 : 66));
                        DrawPromptSample(g, font, format, t, key);
                    }
                    else if (prompt) DrawPromptSample(g, font, format, t, key);
                    else DrawBarSample(g, font, format, t, key);
                }
            }
            finally
            {
                g.Restore(saved);
            }
        }

        private static Font PreviewFont(int size)
        {
            Font font = new Font("JetBrainsMono NFM", size, FontStyle.Bold, GraphicsUnit.Pixel);
            if (font.Name == "JetBrainsMono NFM") return font;
            font.Dispose();
            return new Font(FontFamily.GenericMonospace, size, FontStyle.Bold, GraphicsUnit.Pixel);
        }

        private void DrawBarSample(Graphics g, Font font, StringFormat format, PalettePreset t, string key)
        {
            GraphicsState desktop = g.Save();
            g.TranslateTransform(0, 48);
            g.ScaleTransform(1 / _scale, 1 / _scale);
            g.SetClip(new Rectangle(0, 0, S(400), S(142)), CombineMode.Intersect);
            DrawMiniDesktopMockup(g, new Rectangle(0, -S(30), S(400), S(172)), t);
            g.Restore(desktop);

            bool square = _squareCorners;
            Color accent = PreviewAccent(t.Rose, t.Surface, t.Text);
            format.Alignment = StringAlignment.Center;
            Action<int, int, int, int, int, Color, Color, string> chip = delegate(int x, int y, int width, int height, int radius, Color bgColor, Color fgColor, string label)
            {
                Rectangle bounds = new Rectangle(x, y, width, height);
                int r = square ? 0 : radius;
                using (GraphicsPath path = CreateRoundedRect(bounds, r))
                using (SolidBrush bg = new SolidBrush(bgColor))
                using (SolidBrush fg = new SolidBrush(fgColor))
                {
                    g.FillPath(bg, path);
                    g.DrawString(label, font, fg, bounds, format);
                }
            };
            Action<int, int, string> pill = delegate(int x, int width, string label)
            {
                chip(x, 10, width, 28, 14, t.Surface, accent, label);
            };
            if (key == "classic")
            {
                pill(10, 88, "1  2  3  ♪");
                pill(125, 150, "Fri Dec 31  21:56");
                pill(302, 88, "Wi-Fi  82%");
            }
            else if (key == "islands")
            {
                using (SolidBrush rail = new SolidBrush(t.Surface))
                    g.FillRectangle(rail, 0, 0, 400, 4);
                chip(6, 2, 106, 30, 12, t.Surface, t.Text, "1  2  3  ⊞");
                chip(14, 7, 22, 20, 7, t.Rose, PreviewInk(t.Rose), "1");
                chip(142, 2, 116, 30, 12, t.Surface, t.Text, "21:56   ♪");
                chip(286, 2, 108, 30, 12, t.Surface, accent, "▁▃▅  82%");
            }
            else if (key == "glass")
            {
                Rectangle bar = new Rectangle(10, 8, 380, 30);
                using (GraphicsPath path = CreateRoundedRect(bar, square ? 0 : 14))
                using (SolidBrush bg = new SolidBrush(Color.FromArgb(205, t.Surface)))
                using (Pen border = new Pen(Color.FromArgb(90, t.Text), 1))
                {
                    g.FillPath(bg, path);
                    g.DrawPath(border, path);
                }
                chip(18, 13, 22, 20, 8, t.Rose, PreviewInk(t.Rose), "1");
                using (SolidBrush fg = new SolidBrush(t.Subtle))
                    g.DrawString("2  3  ♪", font, fg, new Rectangle(42, 8, 60, 30), format);
                using (SolidBrush fg = new SolidBrush(t.Text))
                    g.DrawString("Fri 31  21:56", font, fg, new Rectangle(134, 8, 132, 30), format);
                using (SolidBrush fg = new SolidBrush(accent))
                    g.DrawString("CPU  82%", font, fg, new Rectangle(294, 8, 88, 30), format);
            }
            else if (key == "macos")
            {
                using (SolidBrush bg = new SolidBrush(Color.FromArgb(220, t.Surface)))
                    g.FillRectangle(bg, 0, 0, 400, 26);
                using (Pen border = new Pen(Color.FromArgb(75, t.Text), 1))
                    g.DrawLine(border, 0, 26, 400, 26);
                using (SolidBrush fgAccent = new SolidBrush(accent))
                using (SolidBrush fgText = new SolidBrush(t.Text))
                using (SolidBrush fgSub = new SolidBrush(t.Subtle))
                {
                    g.DrawString("◈", font, fgAccent, new Rectangle(8, 0, 22, 26), format);
                    chip(32, 4, 20, 18, 5, t.Rose, PreviewInk(t.Rose), "1");
                    g.DrawString("2  3", font, fgText, new Rectangle(54, 0, 42, 26), format);
                    g.DrawString("♪ Now Playing", font, fgSub, new Rectangle(136, 0, 128, 26), format);
                    g.DrawString("Wi-Fi 82% 21:56", font, fgText, new Rectangle(266, 0, 128, 26), format);
                }
            }
            else if (key == "catelier")
            {
                Rectangle bar = new Rectangle(8, 7, 384, 32);
                using (GraphicsPath path = CreateRoundedRect(bar, square ? 0 : 12))
                using (SolidBrush bg = new SolidBrush(t.Surface))
                using (Pen border = new Pen(t.Overlay, 1))
                {
                    g.FillPath(bg, path);
                    g.DrawPath(border, path);
                }
                chip(15, 11, 76, 24, 8, t.Overlay, t.Text, "1  2  3");
                chip(19, 14, 20, 18, 6, t.Rose, PreviewInk(t.Rose), "1");
                using (SolidBrush fg = new SolidBrush(t.Text))
                    g.DrawString("21:56  Fri", font, fg, new Rectangle(148, 7, 104, 32), format);
                chip(252, 11, 64, 24, 8, t.Overlay, t.Subtle, "CPU 82%");
                chip(322, 11, 62, 24, 8, t.Overlay, accent, "Wi-Fi");
            }
            else if (key == "tonal")
            {
                chip(10, 10, 82, 28, 14, t.Surface, t.Subtle, "");
                chip(20, 20, 24, 8, 4, t.Rose, t.Rose, "");
                chip(50, 20, 9, 8, 4, t.Subtle, t.Subtle, "");
                chip(65, 20, 9, 8, 4, t.Overlay, t.Overlay, "");
                chip(140, 10, 120, 28, 14, t.Rose, PreviewInk(t.Rose), "21:56 · Fri");
                chip(298, 10, 92, 28, 14, t.Surface, accent, "Wi-Fi  82%");
            }
            else if (key == "dwm")
            {
                using (SolidBrush bg = new SolidBrush(t.Background))
                    g.FillRectangle(bg, 0, 0, 400, 24);
                using (SolidBrush active = new SolidBrush(t.Overlay))
                    g.FillRectangle(active, 0, 0, 28, 22);
                using (SolidBrush underline = new SolidBrush(t.Rose))
                    g.FillRectangle(underline, 0, 22, 28, 2);
                using (Pen line = new Pen(t.Overlay, 1))
                {
                    g.DrawLine(line, 0, 24, 400, 24);
                    g.DrawLine(line, 232, 0, 232, 24);
                    g.DrawLine(line, 294, 0, 294, 24);
                    g.DrawLine(line, 344, 0, 344, 24);
                }
                using (SolidBrush fg = new SolidBrush(t.Text))
                using (SolidBrush sub = new SolidBrush(t.Subtle))
                using (SolidBrush acc = new SolidBrush(accent))
                {
                    g.DrawString("1", font, fg, new Rectangle(0, 0, 28, 24), format);
                    g.DrawString("2   3", font, sub, new Rectangle(28, 0, 52, 24), format);
                    g.DrawString("[]=", font, acc, new Rectangle(82, 0, 34, 24), format);
                    g.DrawString("CPU", font, sub, new Rectangle(234, 0, 58, 24), format);
                    g.DrawString("VOL", font, fg, new Rectangle(296, 0, 46, 24), format);
                    g.DrawString("21:56", font, fg, new Rectangle(346, 0, 52, 24), format);
                }
            }
            else if (key == "fluent")
            {
                using (SolidBrush bg = new SolidBrush(Color.FromArgb(218, t.Surface)))
                    g.FillRectangle(bg, 0, 0, 400, 30);
                using (Pen border = new Pen(Color.FromArgb(75, t.Text), 1))
                    g.DrawLine(border, 0, 30, 400, 30);
                chip(8, 5, 76, 20, 5, Color.FromArgb(90, t.Overlay), accent, "◈ Settings");
                chip(132, 5, 22, 20, 5, t.Rose, PreviewInk(t.Rose), "1");
                using (SolidBrush fg = new SolidBrush(t.Text))
                    g.DrawString("2 3   21:56", font, fg, new Rectangle(156, 0, 100, 30), format);
                chip(298, 5, 94, 20, 5, Color.FromArgb(90, t.Overlay), t.Text, "Wi-Fi  82%");
            }
            else
            {
                pill(10, 34, "♪");
                pill(50, 34, "◈");
                pill(137, 60, "21:56");
                pill(203, 60, "◉ · ·");
                pill(304, 46, "82%");
                pill(356, 34, font.Name == "JetBrainsMono NFM" ? "\uf293" : "BT");
            }
        }

        private void DrawPromptSample(Graphics g, Font font, StringFormat format, PalettePreset t, string key)
        {
            bool icons = font.Name == "JetBrainsMono NFM";
            string branch = icons ? "\uf418 main" : "git main";
            float x = 24;
            float y = key == "minimal" ? 95 : 79;
            Action<string, Color> write = delegate(string text, Color color)
            {
                using (SolidBrush brush = new SolidBrush(PreviewAccent(color, t.Background, t.Text)))
                    g.DrawString(text, font, brush, x, y, format);
                x += g.MeasureString(text, font, PointF.Empty, format).Width;
            };
            if (key == "classic")
            {
                write("┌[gui]", t.Iris);
                write(" on " + branch, t.Rose);
            }
            else if (key == "pure" || key == "jetpack" || key == "minimal" || key == "breeze")
            {
                if (key == "jetpack") write(icons ? "\uf07b " : "> ", t.Gold);
                write(key == "breeze" ? "~" : "~/dotfiles ", t.Foam);
                if (key == "pure" || key == "jetpack") write(branch, t.Iris);
            }
            else
            {
                DrawPromptBlocks(g, font, format, t, key, branch, icons);
            }
            if (key != "minimal")
            {
                x = 24;
                y += 32;
            }
            if (key == "classic") write("└[~/dotfiles] ", t.Foam);
            if (key == "rainbow") write("╰─❯", t.Gold);
            else if (key == "classic" || key == "islands") write("λ", t.Rose);
            else write("❯", key == "pure" ? t.Iris : key == "tokyo" ? t.Rose : t.Foam);
            using (SolidBrush cursor = new SolidBrush(t.Text)) g.FillRectangle(cursor, x + 10, y - 10, 10, 20);
        }

        private void DrawPromptBlocks(Graphics g, Font font, StringFormat format, PalettePreset t, string key,
            string branch, bool icons)
        {
            string[] labels = { " gui ", " ~/dev ", " " + branch + " " };
            Color[] colors = { t.Iris, t.Foam, t.Rose };
            if (key == "rainbow") colors = new[] { t.Love, t.Gold, t.Pine };
            if (key == "tokyo")
            {
                labels = new[] { icons ? " \uf17a " : " Win ", " ~/dev ", " main ", " 14:32 " };
                colors = new[] { t.Rose, t.Overlay, t.Surface, t.Overlay };
            }
            float x = 24;
            for (int i = 0; i < labels.Length; i++)
            {
                float width = g.MeasureString(labels[i], font, PointF.Empty, format).Width;
                RectangleF block = new RectangleF(x, 66, width, 26);
                using (GraphicsPath path = CreateRoundedRect(block, key == "islands" ? 13 : 0))
                using (SolidBrush bg = new SolidBrush(colors[i]))
                using (SolidBrush fg = new SolidBrush(PreviewInk(colors[i])))
                {
                    g.FillPath(bg, path);
                    g.DrawString(labels[i], font, fg, x, 79, format);
                    x += width;
                    if (key == "powerline" || key == "rainbow")
                    {
                        g.FillPolygon(bg, new[] { new PointF(x - 1, 66), new PointF(x + 11, 79), new PointF(x - 1, 92) });
                        x += 11;
                    }
                    if (key == "islands") x += 6;
                }
            }
        }

        private static Color PreviewAccent(Color accent, Color background, Color text)
        {
            double a = PreviewLuminance(accent) + 0.05;
            double b = PreviewLuminance(background) + 0.05;
            return Math.Max(a, b) / Math.Min(a, b) >= 4.5 ? accent : text;
        }

        private static Color PreviewInk(Color bg)
        {
            return PreviewLuminance(bg) > 0.179 ? Color.Black : Color.White;
        }

        private static double PreviewLuminance(Color color)
        {
            return 0.2126 * LinearChannel(color.R) + 0.7152 * LinearChannel(color.G) + 0.0722 * LinearChannel(color.B);
        }

        private static double LinearChannel(byte channel)
        {
            double s = channel / 255.0;
            return s <= 0.04045 ? s / 12.92 : Math.Pow((s + 0.055) / 1.055, 2.4);
        }
    }
}
