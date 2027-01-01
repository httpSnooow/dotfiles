using System;
using System.Drawing;
using System.Text.RegularExpressions;

namespace GlazeInactiveDim
{
    internal static class FocusOverlayLayout
    {
        public static bool Eligible(string className, Rectangle monitor, Rectangle window)
        {
            switch (className)
            {
                case "":
                case "Progman":
                case "WorkerW":
                case "Shell_TrayWnd":
                case "Shell_SecondaryTrayWnd":
                case "MultitaskingViewFrame":
                case "Windows.UI.Core.CoreWindow":
                case "#32768":
                    return false;
            }
            return window.Width >= 64 && window.Height >= 32 &&
                window.IntersectsWith(monitor) && !window.Contains(monitor);
        }

        public static Rectangle Marker(Rectangle window, Rectangle work, int dpi, bool bottom,
            bool dot, int width, int thickness)
        {
            double scale = dpi / 96.0;
            int h = (int)Math.Round(Math.Min(10, thickness + (dot ? 2 : 0)) * scale);
            int w = dot ? h : Math.Max(h, (int)Math.Round(width * scale));
            int spacing = (int)Math.Round((10 * scale - h) / 2);
            int y = bottom ? window.Bottom + spacing : window.Top - h - spacing;
            int x = window.X + (window.Width - w) / 2;
            return new Rectangle(Math.Max(work.Left, Math.Min(work.Right - w, x)),
                Math.Max(work.Top, Math.Min(work.Bottom - h, y)), w, h);
        }

        public static double Progress(long elapsed, int duration)
        {
            if (duration <= 0 || elapsed >= duration) return 1;
            double left = 1.0 - (double)elapsed / duration;
            return 1.0 - left * left * left;
        }

        public static Color Accent(string yaml, string key)
        {
            string accent = key == "auto" ? "rose" : key;
            Match section = Regex.Match(yaml + "\n", @"(?m)^accent:[^\n]*\n(?:[ \t#\r].*\n|\n)*", RegexOptions.None, TimeSpan.FromMilliseconds(50));
            Match color = Regex.Match(section.Value, @"(?m)^  " + Regex.Escape(accent) +
                @":[^\n]*\n(?:    .*\n)*?    hex:\s*['""]?#([a-fA-F0-9]{6})\b", RegexOptions.None, TimeSpan.FromMilliseconds(50));
            return color.Success ? Color.FromArgb(255, Color.FromArgb(Convert.ToInt32(color.Groups[1].Value, 16)))
                : SystemColors.Highlight;
        }
    }
}
