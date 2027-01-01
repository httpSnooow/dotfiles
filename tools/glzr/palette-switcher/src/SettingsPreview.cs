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

            format.Alignment = StringAlignment.Center;
            Action<int, int, string> pill = delegate(int x, int width, string label)
            {
                Rectangle bounds = new Rectangle(x, 10, width, 28);
                using (GraphicsPath path = CreateRoundedRect(bounds, 14))
                using (SolidBrush bg = new SolidBrush(t.Surface))
                using (SolidBrush fg = new SolidBrush(PreviewAccent(t.Rose, t.Surface, t.Text)))
                {
                    g.FillPath(bg, path);
                    g.DrawString(label, font, fg, bounds, format);
                }
            };
            if (key == "classic")
            {
                pill(10, 88, "1  2  3  ♪");
                pill(125, 150, "Fri Dec 31  21:56");
                pill(302, 88, "Wi-Fi  82%");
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
