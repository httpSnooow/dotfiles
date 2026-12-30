using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Web.Script.Serialization;

namespace GlazeWorkspaceOverview
{
    public sealed class OverviewTheme
    {
        public Color Base { get; set; }
        public Color Surface { get; set; }
        public Color Overlay { get; set; }
        public Color Muted { get; set; }
        public Color Subtle { get; set; }
        public Color Text { get; set; }
        public Color Rose { get; set; }
        public Color Love { get; set; }
        public Color Gold { get; set; }
        public Color Pine { get; set; }
        public Color Foam { get; set; }
        public Color Iris { get; set; }
        public bool IsSolid { get; set; }

        public bool IsLight
        {
            get
            {
                double lum = (0.2126 * Base.R + 0.7152 * Base.G + 0.0722 * Base.B) / 255.0;
                return lum > 0.55;
            }
        }

        public static OverviewTheme Default()
        {
            return new OverviewTheme
            {
                Base = ParseColor("#0c0b0f", Color.FromArgb(12, 11, 15)),
                Surface = ParseColor("#1a1720", Color.FromArgb(26, 23, 32)),
                Overlay = ParseColor("#26222f", Color.FromArgb(38, 34, 47)),
                Muted = ParseColor("#6e6a86", Color.FromArgb(110, 106, 134)),
                Subtle = ParseColor("#908caa", Color.FromArgb(144, 140, 170)),
                Text = ParseColor("#f8f2f5", Color.FromArgb(248, 242, 245)),
                Rose = ParseColor("#bea3c7", Color.FromArgb(190, 163, 199)),
                Love = ParseColor("#eb6f92", Color.FromArgb(235, 111, 146)),
                Gold = ParseColor("#f6c177", Color.FromArgb(246, 193, 119)),
                Pine = ParseColor("#31748f", Color.FromArgb(49, 116, 143)),
                Foam = ParseColor("#9ccfd8", Color.FromArgb(156, 207, 216)),
                Iris = ParseColor("#c4a7e7", Color.FromArgb(196, 167, 231)),
                IsSolid = false
            };
        }

        public static OverviewTheme LoadFromFile(string path)
        {
            if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
                return Default();
            try
            {
                return LoadFromJson(File.ReadAllText(path));
            }
            catch
            {
                return Default();
            }
        }

        public static OverviewTheme LoadFromJson(string json)
        {
            OverviewTheme t = Default();
            if (string.IsNullOrWhiteSpace(json)) return t;
            try
            {
                JavaScriptSerializer ser = new JavaScriptSerializer();
                Dictionary<string, object> map = ser.Deserialize<Dictionary<string, object>>(json);
                if (map == null) return t;

                t.Base = GetColor(map, "base", t.Base);
                t.Surface = GetColor(map, "surface", t.Surface);
                t.Overlay = GetColor(map, "overlay", t.Overlay);
                t.Muted = GetColor(map, "muted", t.Muted);
                t.Subtle = GetColor(map, "subtle", t.Subtle);
                t.Text = GetColor(map, "text", t.Text);
                t.Rose = GetColor(map, "rose", t.Rose);
                t.Love = GetColor(map, "love", t.Love);
                t.Gold = GetColor(map, "gold", t.Gold);
                t.Pine = GetColor(map, "pine", t.Pine);
                t.Foam = GetColor(map, "foam", t.Foam);
                t.Iris = GetColor(map, "iris", t.Iris);

                object styleObj;
                if (map.TryGetValue("surfaceStyle", out styleObj) && styleObj is string)
                    t.IsSolid = string.Equals(((string)styleObj).Trim(), "solid", StringComparison.OrdinalIgnoreCase);
            }
            catch
            {
            }
            return t;
        }

        public static bool LoadIsSquareCorners(string cornersPath)
        {
            try
            {
                if (string.IsNullOrWhiteSpace(cornersPath) || !File.Exists(cornersPath))
                    return false;
                return File.ReadAllText(cornersPath).IndexOf("\"square\"", StringComparison.OrdinalIgnoreCase) >= 0;
            }
            catch
            {
                return false;
            }
        }

        public static Color Blend(Color a, Color b, float t)
        {
            if (t <= 0f) return a;
            if (t >= 1f) return b;
            int r = (int)Math.Round(a.R + (b.R - a.R) * t);
            int g = (int)Math.Round(a.G + (b.G - a.G) * t);
            int bl = (int)Math.Round(a.B + (b.B - a.B) * t);
            return Color.FromArgb(255, ClampByte(r), ClampByte(g), ClampByte(bl));
        }

        private static int ClampByte(int v)
        {
            if (v < 0) return 0;
            if (v > 255) return 255;
            return v;
        }

        private static Color GetColor(Dictionary<string, object> map, string key, Color fallback)
        {
            object val;
            if (map.TryGetValue(key, out val) && val is string)
                return ParseColor((string)val, fallback);
            return fallback;
        }

        private static Color ParseColor(string hex, Color fallback)
        {
            try { return ColorTranslator.FromHtml(hex.Trim()); }
            catch { return fallback; }
        }
    }
}
